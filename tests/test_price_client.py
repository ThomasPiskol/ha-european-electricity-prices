"""Verify price requests and schedules at the HTTP boundary."""

import gzip
import traceback
from datetime import UTC, datetime
from decimal import Decimal
from itertools import pairwise
from typing import TYPE_CHECKING
from unittest.mock import patch

import aiohttp
import pytest
from aiohttp import web
from freezegun import freeze_time

from custom_components.grid_price.price_client import (
    EntsoeAmbiguousDataError,
    EntsoeAuthenticationError,
    EntsoeCommunicationError,
    EntsoeInvalidDocumentError,
    EntsoePriceClient,
    EntsoeRateLimitError,
    EntsoeRequestError,
    EntsoeServerError,
)
from custom_components.grid_price.price_models import (
    DE_LU,
    Auction,
    PriceSchedule,
    ScheduleStatus,
)

if TYPE_CHECKING:
    from pytest_aiohttp import AiohttpServer

pytestmark = [
    pytest.mark.usefixtures("socket_enabled"),
    pytest.mark.allow_hosts(["127.0.0.1"]),
]
TEST_TOKEN = "synthetic-secret"  # noqa: S105 -- Synthetic credential, never sent externally.


def price_document(series: str) -> str:
    """Wrap synthetic price series in an ENTSO-E document."""
    return (
        '<Publication_MarketDocument xmlns="'
        'urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:3">'
        f"<type>A44</type>{series}</Publication_MarketDocument>"
    )


def price_series(
    points: str,
    *,
    start: str = "2026-12-06T23:00Z",
    end: str = "2026-12-07T23:00Z",
    resolution: str = "PT60M",
    curve: str = "A01",
    currency: str = "EUR",
    sequence: str | None = "1",
) -> str:
    """Create a synthetic series without copying real market data."""
    classification = (
        ""
        if sequence is None
        else "<classificationSequence_AttributeInstanceComponent.position>"
        f"{sequence}</classificationSequence_AttributeInstanceComponent.position>"
    )
    return (
        "<TimeSeries><in_Domain.mRID>10Y1001A1001A82H</in_Domain.mRID>"
        "<out_Domain.mRID>10Y1001A1001A82H</out_Domain.mRID>"
        "<contract_MarketAgreement.type>A01</contract_MarketAgreement.type>"
        f"{classification}"
        f"<currency_Unit.name>{currency}</currency_Unit.name>"
        "<price_Measure_Unit.name>MWH</price_Measure_Unit.name>"
        f"<curveType>{curve}</curveType><Period><timeInterval>"
        f"<start>{start}</start><end>{end}</end></timeInterval>"
        f"<resolution>{resolution}</resolution>{points}</Period></TimeSeries>"
    )


def point(position: int, price: str) -> str:
    """Create one synthetic point."""
    return (
        f"<Point><position>{position}</position>"
        f"<price.amount>{price}</price.amount></Point>"
    )


async def fetch_prices(
    aiohttp_server: AiohttpServer,
    body: str | bytes,
    *,
    start: datetime = datetime(2026, 12, 6, 23, tzinfo=UTC),
    end: datetime = datetime(2026, 12, 7, 23, tzinfo=UTC),
    status: int = 200,
    headers: dict[str, str] | None = None,
) -> tuple[PriceSchedule, ...]:
    """Fetch through a local HTTP server using the real client."""

    async def respond(_request: web.Request) -> web.Response:
        return web.Response(
            body=body.encode() if isinstance(body, str) else body,
            status=status,
            headers=headers,
        )

    app = web.Application()
    app.router.add_get("/api", respond)
    server = await aiohttp_server(app, access_log=None)
    with patch(
        "custom_components.grid_price.price_client.API_URL",
        str(server.make_url("/api")),
    ):
        async with aiohttp.ClientSession() as session:
            return await EntsoePriceClient(TEST_TOKEN, session).async_fetch(
                DE_LU, start, end
            )


@pytest.mark.asyncio
async def test_requests_market_day_and_preserves_signed_kwh_prices(
    aiohttp_server: AiohttpServer,
) -> None:
    """The requested market day yields signed prices in currency/kWh."""
    requests: list[dict[str, str]] = []
    body = price_document(price_series(point(1, "100") + point(2, "-50")))

    async def respond(request: web.Request) -> web.Response:
        requests.append(dict(request.query))
        return web.Response(text=body, content_type="application/xml")

    app = web.Application()
    app.router.add_get("/api", respond)
    server = await aiohttp_server(app, access_log=None)
    with patch(
        "custom_components.grid_price.price_client.API_URL",
        str(server.make_url("/api")),
    ):
        async with aiohttp.ClientSession() as session:
            with patch.object(session, "get", wraps=session.get) as get:
                schedules = await EntsoePriceClient(TEST_TOKEN, session).async_fetch(
                    DE_LU,
                    datetime(2026, 12, 6, 23, tzinfo=UTC),
                    datetime(2026, 12, 7, 23, tzinfo=UTC),
                )
                assert get.call_args.kwargs["timeout"].total == 30

    assert requests == [
        {
            "securityToken": "synthetic-secret",
            "documentType": "A44",
            "in_Domain": "10Y1001A1001A82H",
            "out_Domain": "10Y1001A1001A82H",
            "contract_MarketAgreement.type": "A01",
            "periodStart": "202612062300",
            "periodEnd": "202612072300",
            "classificationSequence_AttributeInstanceComponent.position": "1",
        }
    ]
    assert len(schedules) == 1
    assert schedules[0].status == ScheduleStatus.PARTIAL
    assert schedules[0].currency == "EUR"
    assert schedules[0].delivery_date.isoformat() == "2026-12-07"
    assert [
        (interval.start, interval.end, interval.price)
        for interval in schedules[0].intervals
    ] == [
        (
            datetime(2026, 12, 6, 23, tzinfo=UTC),
            datetime(2026, 12, 7, 0, tzinfo=UTC),
            Decimal("0.1"),
        ),
        (
            datetime(2026, 12, 7, 0, tzinfo=UTC),
            datetime(2026, 12, 7, 1, tzinfo=UTC),
            Decimal("-0.05"),
        ),
    ]


@pytest.mark.parametrize(
    ("curve", "expected_prices"),
    [
        ("A03", ("0.1", "0.1", "0.1", "0.1", "0.2", "0.2", "0.2", "0.2")),
        ("A01", ("0.1", "0.2")),
    ],
)
async def test_change_points_expand_but_missing_sequential_points_do_not(
    aiohttp_server: AiohttpServer,
    curve: str,
    expected_prices: tuple[str, ...],
) -> None:
    """A03 defines blocks, whereas absent A01 positions remain missing."""
    schedules = await fetch_prices(
        aiohttp_server,
        price_document(
            price_series(
                point(1, "100") + point(5, "200"),
                end="2026-12-07T01:00Z",
                resolution="PT15M",
                curve=curve,
            )
        ),
    )
    assert tuple(i.price for i in schedules[0].intervals) == tuple(
        Decimal(price) for price in expected_prices
    )
    assert schedules[0].intervals[0].end == datetime(2026, 12, 6, 23, 15, tzinfo=UTC)
    assert schedules[0].status == ScheduleStatus.PARTIAL


@pytest.mark.parametrize(
    ("start", "end", "resolution", "count", "first", "last"),
    [
        (
            "2026-03-29T00:00:00+01:00",
            "2026-03-30T00:00:00+02:00",
            "PT15M",
            92,
            "2026-03-28T23:00:00+00:00",
            "2026-03-29T22:00:00+00:00",
        ),
        (
            "2026-10-25T00:00:00+02:00",
            "2026-10-26T00:00:00+01:00",
            "PT15M",
            100,
            "2026-10-24T22:00:00+00:00",
            "2026-10-25T23:00:00+00:00",
        ),
        (
            "2026-12-07T00:00:00+01:00",
            "2026-12-08T00:00:00+01:00",
            "PT30M",
            48,
            "2026-12-06T23:00:00+00:00",
            "2026-12-07T23:00:00+00:00",
        ),
        (
            "2026-12-07T00:00:00+01:00",
            "2026-12-08T00:00:00+01:00",
            "PT60M",
            24,
            "2026-12-06T23:00:00+00:00",
            "2026-12-07T23:00:00+00:00",
        ),
    ],
)
async def test_complete_market_days_preserve_dst_and_native_resolution(
    aiohttp_server: AiohttpServer,
    start: str,
    end: str,
    resolution: str,
    count: int,
    first: str,
    last: str,
) -> None:
    """A complete local market day is covered exactly by native UTC intervals."""
    schedules = await fetch_prices(
        aiohttp_server,
        price_document(
            price_series(
                point(1, "123.456789"),
                start=first,
                end=last,
                curve="A03",
                resolution=resolution,
            )
        ),
        start=datetime.fromisoformat(start),
        end=datetime.fromisoformat(end),
    )
    schedule = schedules[0]
    assert schedule.status == ScheduleStatus.COMPLETE
    assert schedule.start.isoformat() == first
    assert schedule.end.isoformat() == last
    assert len(schedule.intervals) == count
    assert schedule.intervals[0].start.isoformat() == first
    assert schedule.intervals[-1].end.isoformat() == last
    assert all(i.price == Decimal("0.123456789") for i in schedule.intervals)
    assert len({i.start for i in schedule.intervals}) == count
    assert all(left.end == right.start for left, right in pairwise(schedule.intervals))


@pytest.mark.parametrize("status", [200, 400])
@pytest.mark.parametrize(
    "text",
    [
        "No matching data found",
        # Current ENTSO-E wording names the data item and interval.
        (
            "No matching data found for Data item ENERGY_PRICES [12.1.D] "
            "(10Y1001A1001A82H, 10Y1001A1001A82H) and interval "
            "2026-12-06T23:00:00Z/2026-12-07T23:00:00Z."
        ),
    ],
)
async def test_explicit_no_matching_data_is_a_publication_outcome(
    aiohttp_server: AiohttpServer, status: int, text: str
) -> None:
    """No-data is distinct from malformed requests even with the same code."""
    body = (
        '<Acknowledgement_MarketDocument xmlns="'
        'urn:iec62325.351:tc57wg16:451-1:acknowledgementdocument:7:0">'
        f"<Reason><code>999</code><text>{text}</text></Reason>"
        "</Acknowledgement_MarketDocument>"
    )
    schedules = await fetch_prices(aiohttp_server, body, status=status)
    assert schedules[0].status == ScheduleStatus.NO_DATA
    assert schedules[0].intervals == ()
    assert schedules[0].currency is None
    assert schedules[0].delivery_date.isoformat() == "2026-12-07"


async def test_generic_999_rejection_is_not_an_empty_success(
    aiohttp_server: AiohttpServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An unknown rejection is an error, not unpublished prices."""
    body = (
        "<Acknowledgement_MarketDocument><Reason><code>999</code>"
        "<text>Invalid parameters synthetic-secret</text></Reason>"
        "</Acknowledgement_MarketDocument>"
    )
    with pytest.raises(EntsoeRequestError, match="rejected") as raised:
        await fetch_prices(aiohttp_server, body)
    assert TEST_TOKEN not in "".join(traceback.format_exception(raised.value))
    assert TEST_TOKEN not in caplog.text


@pytest.mark.parametrize(
    "body",
    [
        "<html>synthetic-secret</html>",
        "<Publication_MarketDocument>",
        price_document(
            price_series(point(1, "100")).replace(
                "<currency_Unit.name>EUR</currency_Unit.name>", ""
            )
        ),
        price_document(price_series(point(1, "NaN"))),
        price_document(price_series(point(1, "Infinity"))),
        price_document(price_series(point(1, "1E-1999999999999999997"))),
        price_document(price_series(point(1, "synthetic-secret"))),
        price_document(
            price_series(point(1, "100")).replace(
                "<position>1</position>", "<position>synthetic-secret</position>"
            )
        ),
        price_document(price_series(point(0, "100"))),
        price_document(price_series(point(25, "100"))),
        price_document(price_series(point(1, "100") + point(1, "200"))),
        price_document(price_series(point(1, "100"), resolution="PT5M")),
        price_document(price_series(point(1, "100"), curve="A99")),
        price_document(price_series(point(1, "100"), start="2026-12-06T23:00")),
        price_document(price_series(point(1, "100"), start="0001-01-01T00:00+01:00")),
        price_document(price_series(point(1, "100"), end="2026-12-06T22:00Z")),
        price_document(price_series(point(1, "100"), end="2026-12-07T00:01Z")),
        price_document(
            price_series(point(1, "100")).replace(
                "10Y1001A1001A82H", "10YAT-APG------L"
            )
        ),
        price_document(
            price_series(point(1, "100")).replace(
                "<price_Measure_Unit.name>MWH", "<price_Measure_Unit.name>KWH"
            )
        ),
        price_document(
            price_series(point(1, "100")).replace(
                "<contract_MarketAgreement.type>A01",
                "<contract_MarketAgreement.type>A07",
            )
        ),
        price_document(price_series(point(1, "100"), currency="synthetic-secret")),
        price_document(price_series(point(1, "100"), currency="USD")),
        price_document(price_series(point(2, "100"), curve="A03")),
        price_document(
            price_series(point(1, "100"), currency="EUR")
            + price_series(point(2, "100"), currency="USD")
        ),
        price_document(price_series(point(1, "100"), sequence="2")),
        price_document(price_series(point(1, "100"), sequence=None)),
    ],
)
async def test_invalid_data_is_rejected_instead_of_becoming_prices(
    aiohttp_server: AiohttpServer, body: str, caplog: pytest.LogCaptureFixture
) -> None:
    """Invalid metadata, positions and amounts never form usable schedules."""
    with pytest.raises(EntsoeInvalidDocumentError) as raised:
        await fetch_prices(aiohttp_server, body)
    assert TEST_TOKEN not in "".join(traceback.format_exception(raised.value))
    assert TEST_TOKEN not in caplog.text


async def test_multiple_periods_and_identical_series_form_one_schedule(
    aiohttp_server: AiohttpServer,
) -> None:
    """Complementary periods are joined and identical intervals deduplicated."""
    first = price_series(point(1, "100"), end="2026-12-07T01:00Z", curve="A03")
    second = price_series(point(1, "200"), start="2026-12-07T01:00Z", curve="A03")
    second_period = second.split("<Period>", 1)[1].split("</Period>", 1)[0]
    combined = first.replace(
        "</TimeSeries>", f"<Period>{second_period}</Period></TimeSeries>"
    )
    schedules = await fetch_prices(
        aiohttp_server, price_document(combined + first + second)
    )
    assert schedules[0].status == ScheduleStatus.COMPLETE
    assert len(schedules[0].intervals) == 24
    assert tuple(i.price for i in schedules[0].intervals[:2]) == (
        Decimal("0.1"),
        Decimal("0.1"),
    )
    assert all(i.price == Decimal("0.2") for i in schedules[0].intervals[2:])


async def test_series_without_periods_is_not_unpublished_data(
    aiohttp_server: AiohttpServer,
) -> None:
    """Missing structure is invalid XML data, not a successful partial schedule."""
    metadata = price_series(point(1, "100")).split("<Period>", 1)[0]
    with pytest.raises(EntsoeInvalidDocumentError, match="periods"):
        await fetch_prices(aiohttp_server, price_document(f"{metadata}</TimeSeries>"))


@pytest.mark.parametrize("series_count", [99, 100])
async def test_full_series_page_cannot_hide_conflicting_prices(
    aiohttp_server: AiohttpServer, series_count: int
) -> None:
    """A response at the documented page limit cannot prove unambiguous coverage."""
    body = price_document(price_series(point(1, "100"), curve="A03") * series_count)
    if series_count == 100:
        with pytest.raises(EntsoeInvalidDocumentError, match="truncated"):
            await fetch_prices(aiohttp_server, body)
    else:
        schedules = await fetch_prices(aiohttp_server, body)
        assert schedules[0].status == ScheduleStatus.COMPLETE
        assert len(schedules[0].intervals) == 24


async def test_exaa_selection_requests_and_accepts_only_sequence_two(
    aiohttp_server: AiohttpServer,
) -> None:
    """The EXAA auction is ENTSO-E sequence 2; SDAC series are not mixed in."""
    requests: list[dict[str, str]] = []

    async def respond(request: web.Request) -> web.Response:
        requests.append(dict(request.query))
        sequence = request.query[
            "classificationSequence_AttributeInstanceComponent.position"
        ]
        return web.Response(
            text=price_document(price_series(point(1, "100"), sequence=sequence)),
            content_type="application/xml",
        )

    app = web.Application()
    app.router.add_get("/api", respond)
    server = await aiohttp_server(app, access_log=None)
    with patch(
        "custom_components.grid_price.price_client.API_URL",
        str(server.make_url("/api")),
    ):
        async with aiohttp.ClientSession() as session:
            schedules = await EntsoePriceClient(
                TEST_TOKEN, session, Auction.EXAA
            ).async_fetch(
                DE_LU,
                datetime(2026, 12, 6, 23, tzinfo=UTC),
                datetime(2026, 12, 7, 23, tzinfo=UTC),
            )

    assert [
        r["classificationSequence_AttributeInstanceComponent.position"]
        for r in requests
    ] == ["2"]
    assert schedules[0].intervals[0].price == Decimal("0.1")


async def test_competing_auction_prices_fail_explicitly(
    aiohttp_server: AiohttpServer,
) -> None:
    """Conflicting prices cannot be averaged or selected by response order."""
    body = price_document(
        price_series(point(1, "100"), curve="A03")
        + price_series(point(1, "200"), curve="A03")
    )
    with pytest.raises(EntsoeAmbiguousDataError, match="Conflicting"):
        await fetch_prices(aiohttp_server, body)


async def test_conversion_does_not_round_to_decimal_context_precision(
    aiohttp_server: AiohttpServer,
) -> None:
    """Unit conversion preserves every published digit."""
    schedules = await fetch_prices(
        aiohttp_server,
        price_document(price_series(point(1, "123.456789012345678901234567890123"))),
    )
    assert schedules[0].intervals[0].price == Decimal(
        "0.123456789012345678901234567890123"
    )


async def test_today_and_tomorrow_have_independent_publication_outcomes(
    aiohttp_server: AiohttpServer,
) -> None:
    """A published today does not masquerade as a no-data tomorrow response."""
    requested: list[tuple[str, str]] = []

    async def respond(request: web.Request) -> web.Response:
        requested.append((request.query["periodStart"], request.query["periodEnd"]))
        if request.query["periodStart"] == "202612062300":
            body = price_document(price_series(point(1, "100"), curve="A03"))
        else:
            body = (
                "<Acknowledgement_MarketDocument><Reason><code>999</code>"
                "<text>No matching data found</text></Reason>"
                "</Acknowledgement_MarketDocument>"
            )
        return web.Response(text=body)

    app = web.Application()
    app.router.add_get("/api", respond)
    server = await aiohttp_server(app, access_log=None)
    with patch(
        "custom_components.grid_price.price_client.API_URL",
        str(server.make_url("/api")),
    ):
        async with aiohttp.ClientSession() as session:
            schedules = await EntsoePriceClient(TEST_TOKEN, session).async_fetch(
                DE_LU,
                datetime.fromisoformat("2026-12-07T00:00:00+01:00"),
                datetime.fromisoformat("2026-12-09T00:00:00+01:00"),
            )

    assert requested == [
        ("202612062300", "202612072300"),
        ("202612072300", "202612082300"),
    ]
    assert [
        (s.delivery_date.isoformat(), s.status, len(s.intervals)) for s in schedules
    ] == [
        ("2026-12-07", ScheduleStatus.COMPLETE, 24),
        ("2026-12-08", ScheduleStatus.NO_DATA, 0),
    ]


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (datetime(2026, 12, 7), datetime(2026, 12, 8)),  # noqa: DTZ001 -- Invalid input.
        (
            datetime(2026, 12, 7, 0, tzinfo=UTC),
            datetime(2026, 12, 8, 0, tzinfo=UTC),
        ),
        (
            datetime(2026, 12, 7, 23, tzinfo=UTC),
            datetime(2026, 12, 6, 23, tzinfo=UTC),
        ),
        (
            datetime(2026, 12, 6, 23, tzinfo=UTC),
            datetime(2026, 12, 9, 23, tzinfo=UTC),
        ),
    ],
)
async def test_invalid_delivery_windows_fail_before_network_access(
    start: datetime, end: datetime
) -> None:
    """Only aware midnight-to-midnight windows of one or two days are valid."""
    async with aiohttp.ClientSession() as session:
        with pytest.raises(ValueError, match="delivery"):
            await EntsoePriceClient(TEST_TOKEN, session).async_fetch(DE_LU, start, end)


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, EntsoeAuthenticationError),
        (403, EntsoeAuthenticationError),
        (429, EntsoeRateLimitError),
        (500, EntsoeServerError),
        (503, EntsoeServerError),
        (404, EntsoeRequestError),
        (302, EntsoeRequestError),
    ],
)
async def test_http_errors_are_classified_without_leaking_tokens(
    aiohttp_server: AiohttpServer,
    caplog: pytest.LogCaptureFixture,
    status: int,
    error: type[Exception],
) -> None:
    """HTTP failures are errors even when the body resembles valid prices."""
    body = price_document(price_series(point(1, "100"), curve="A03"))
    with pytest.raises(error) as raised:
        await fetch_prices(aiohttp_server, body, status=status)
    assert "synthetic-secret" not in "".join(traceback.format_exception(raised.value))
    assert "synthetic-secret" not in caplog.text


@pytest.mark.parametrize(
    ("retry_after", "expected"),
    [("1200.1", 1201), ("1", 600), ("NaN", 600), ("invalid", 600)],
)
async def test_rate_limits_preserve_longer_advice_with_safe_minimum(
    aiohttp_server: AiohttpServer, retry_after: str, expected: int
) -> None:
    """A rate-limit error carries safe backoff advice for the coordinator."""
    with pytest.raises(EntsoeRateLimitError) as raised:
        await fetch_prices(
            aiohttp_server,
            "synthetic-secret",
            status=429,
            headers={"Retry-After": retry_after},
        )
    assert raised.value.retry_after == expected


async def test_rate_limit_http_date_is_preserved(
    aiohttp_server: AiohttpServer,
) -> None:
    """An absolute retry date yields the actual requested delay, not a default."""
    with (
        freeze_time("2026-12-07T00:00:00Z", real_asyncio=True),
        pytest.raises(EntsoeRateLimitError) as raised,
    ):
        await fetch_prices(
            aiohttp_server,
            "rate limited",
            status=429,
            headers={"Retry-After": "Mon, 07 Dec 2026 00:20:00 GMT"},
        )
    assert raised.value.retry_after == 1200


@pytest.mark.parametrize(
    "exception",
    [
        TimeoutError("synthetic-secret"),
        aiohttp.ClientConnectionError("synthetic-secret"),
        aiohttp.ClientPayloadError("synthetic-secret"),
    ],
)
async def test_transport_errors_are_sanitized(
    exception: Exception, caplog: pytest.LogCaptureFixture
) -> None:
    """Only a safe transport category is exposed, including traceback output."""
    async with aiohttp.ClientSession() as session:
        with (
            patch.object(session, "get", side_effect=exception),
            pytest.raises(EntsoeCommunicationError) as raised,
        ):
            await EntsoePriceClient(TEST_TOKEN, session).async_fetch(
                DE_LU,
                datetime(2026, 12, 6, 23, tzinfo=UTC),
                datetime(2026, 12, 7, 23, tzinfo=UTC),
            )
    assert "synthetic-secret" not in "".join(traceback.format_exception(raised.value))
    assert "synthetic-secret" not in caplog.text


@pytest.mark.parametrize("extra", [0, 1])
async def test_response_limit_is_enforced_after_decompression(
    aiohttp_server: AiohttpServer, extra: int
) -> None:
    """A 5 MiB document is accepted; a larger decompressed document is not."""
    document = price_document(price_series(point(1, "100"), curve="A03"))
    body = document.encode() + b" " * (5 * 1024 * 1024 - len(document) + extra)
    compressed = gzip.compress(body)
    if extra:
        with pytest.raises(EntsoeInvalidDocumentError, match="5 MiB"):
            await fetch_prices(
                aiohttp_server,
                compressed,
                headers={"Content-Encoding": "gzip"},
            )
    else:
        schedules = await fetch_prices(
            aiohttp_server, compressed, headers={"Content-Encoding": "gzip"}
        )
        assert schedules[0].status == ScheduleStatus.COMPLETE


async def test_entity_declarations_are_rejected(
    aiohttp_server: AiohttpServer,
) -> None:
    """Untrusted XML cannot expand declared entities into prices."""
    body = (
        '<!DOCTYPE Publication_MarketDocument [<!ENTITY price "100">]>'
        + price_document(price_series(point(1, "&price;"), curve="A03"))
    )
    with pytest.raises(EntsoeInvalidDocumentError, match="declarations"):
        await fetch_prices(aiohttp_server, body)
