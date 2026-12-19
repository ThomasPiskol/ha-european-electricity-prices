"""Verify Energy-Charts price retrieval at the `async_fetch_day` seam."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

import aiohttp
import pytest
from freezegun import freeze_time
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.german_electricity_prices.energy_charts_client import (
    EnergyChartsPriceClient,
)
from custom_components.german_electricity_prices.price_models import (
    DE_LU,
    PriceSchedule,
    ScheduleStatus,
)
from custom_components.german_electricity_prices.price_source import (
    DataSource,
    PriceCommunicationError,
    PriceInvalidDataError,
    PriceRateLimitError,
    PriceRequestError,
    PriceServerError,
    PriceSourceError,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.test_util.aiohttp import (
        AiohttpClientMocker,
    )

FIXTURES = Path(__file__).parent / "fixtures" / "energy_charts"
API_URL = "https://api.energy-charts.info/price"
DAY = date(2026, 12, 7)


def fixture_text(name: str) -> str:
    """Return a recorded-shape Energy-Charts response."""
    return (FIXTURES / name).read_text(encoding="utf-8")


async def fetch(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    body: str,
    day: date = DAY,
    **response: object,
) -> PriceSchedule:
    """Fetch one delivery day from a mocked Energy-Charts API."""
    aioclient_mock.get(API_URL, text=body, **response)
    client = EnergyChartsPriceClient(async_get_clientsession(hass))
    return await client.async_fetch_day(DE_LU, day)


async def test_complete_day_becomes_price_intervals_in_eur_per_kwh(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A full 15-minute day becomes 96 contiguous intervals in EUR/kWh."""
    schedule = await fetch(hass, aioclient_mock, fixture_text("complete_day.json"))

    assert schedule.status is ScheduleStatus.COMPLETE
    assert schedule.currency == "EUR"
    assert schedule.delivery_date == DAY
    assert schedule.start == datetime(2026, 12, 6, 23, tzinfo=UTC)
    assert schedule.end == datetime(2026, 12, 7, 23, tzinfo=UTC)
    assert len(schedule.intervals) == 96
    first, last = schedule.intervals[0], schedule.intervals[-1]
    assert (first.start, first.end, first.price) == (
        datetime(2026, 12, 6, 23, 0, tzinfo=UTC),
        datetime(2026, 12, 6, 23, 15, tzinfo=UTC),
        Decimal("0.05"),
    )
    assert (last.start, last.end, last.price) == (
        datetime(2026, 12, 7, 22, 45, tzinfo=UTC),
        datetime(2026, 12, 7, 23, 0, tzinfo=UTC),
        Decimal("0.07375"),
    )
    # The fixture's 41st interval, 10:00 Berlin, is a negative price of -5.50 EUR/MWh.
    assert schedule.intervals[40].start == datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
    assert schedule.intervals[40].price == Decimal("-0.0055")


async def test_source_identity_and_attribution(hass: HomeAssistant) -> None:
    """The client names its data source and credits Energy-Charts and SMARD."""
    client = EnergyChartsPriceClient(async_get_clientsession(hass))
    assert client.data_source is DataSource.ENERGY_CHARTS
    assert client.attribution == (
        "Data: Energy-Charts.info (Fraunhofer ISE), "
        "Bundesnetzagentur | SMARD.de, CC BY 4.0"
    )


async def test_request_asks_for_one_delivery_day_of_the_zone(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """One refresh of one delivery day sends exactly one request without credentials."""
    await fetch(hass, aioclient_mock, fixture_text("complete_day.json"))

    assert aioclient_mock.call_count == 1
    method, url, data, headers = aioclient_mock.mock_calls[0]
    assert method == "GET"
    assert url.query == {"bzn": "DE-LU", "start": "2026-12-07", "end": "2026-12-07"}
    assert str(url).startswith(API_URL)
    assert data is None
    assert not {"authorization", "x-api-key"} & {k.lower() for k in headers or {}}


def mutated(name: str, **changes: object) -> str:
    """Return a fixture with some top-level fields replaced."""
    return json.dumps({**json.loads(fixture_text(name)), **changes})


async def test_spring_forward_day_has_92_intervals(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The 23-hour delivery day yields 92 intervals and still completes."""
    schedule = await fetch(
        hass,
        aioclient_mock,
        fixture_text("spring_forward_day.json"),
        date(2027, 3, 28),
    )

    assert schedule.status is ScheduleStatus.COMPLETE
    assert len(schedule.intervals) == 92
    assert schedule.start == datetime(2027, 3, 27, 23, tzinfo=UTC)
    assert schedule.end == datetime(2027, 3, 28, 22, tzinfo=UTC)
    assert schedule.intervals[-1].end == datetime(2027, 3, 28, 22, tzinfo=UTC)


async def test_fall_back_day_has_100_intervals(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The 25-hour delivery day yields 100 intervals and still completes."""
    schedule = await fetch(
        hass,
        aioclient_mock,
        fixture_text("fall_back_day.json"),
        date(2026, 10, 25),
    )

    assert schedule.status is ScheduleStatus.COMPLETE
    assert len(schedule.intervals) == 100
    assert schedule.start == datetime(2026, 10, 24, 22, tzinfo=UTC)
    assert schedule.end == datetime(2026, 10, 25, 23, tzinfo=UTC)
    assert schedule.intervals[-1].end == datetime(2026, 10, 25, 23, tzinfo=UTC)


async def test_null_prices_are_gaps_and_make_the_day_partial(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Null prices produce no interval and never a zero price."""
    schedule = await fetch(hass, aioclient_mock, fixture_text("day_with_nulls.json"))

    assert schedule.status is ScheduleStatus.PARTIAL
    assert schedule.currency == "EUR"
    assert len(schedule.intervals) == 84
    assert [(i.start, i.price) for i in schedule.intervals[:1]] == [
        (datetime(2026, 12, 7, 0, 0, tzinfo=UTC), Decimal("0.051"))
    ]
    # Midday gap: 11:30 and 11:45 UTC are null, 11:15 and 12:00 are known.
    by_start = {i.start: i.price for i in schedule.intervals}
    assert datetime(2026, 12, 7, 11, 15, tzinfo=UTC) in by_start
    assert datetime(2026, 12, 7, 11, 30, tzinfo=UTC) not in by_start
    assert datetime(2026, 12, 7, 11, 45, tzinfo=UTC) not in by_start
    assert by_start[datetime(2026, 12, 7, 12, 0, tzinfo=UTC)] == Decimal("0.063")
    # The trailing nulls (an unpublished evening) leave the last interval at 21:30 UTC.
    assert schedule.intervals[-1].end == datetime(2026, 12, 7, 21, 30, tzinfo=UTC)
    assert Decimal(0) not in by_start.values()


async def test_a_day_of_only_nulls_has_no_data(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A day without any known price is reported as no data, not as zero prices."""
    body = mutated("complete_day.json", price=[None] * 96)

    schedule = await fetch(hass, aioclient_mock, body)

    assert schedule.status is ScheduleStatus.NO_DATA
    assert schedule.currency is None
    assert schedule.intervals == ()


async def test_a_partly_published_day_is_partial(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Intervals that stop before midnight leave the day partial."""
    document = json.loads(fixture_text("complete_day.json"))
    body = mutated(
        "complete_day.json",
        unix_seconds=document["unix_seconds"][:48],
        price=document["price"][:48],
    )

    schedule = await fetch(hass, aioclient_mock, body)

    assert schedule.status is ScheduleStatus.PARTIAL
    assert len(schedule.intervals) == 48
    assert schedule.intervals[-1].end == datetime(2026, 12, 7, 11, 0, tzinfo=UTC)


async def test_hourly_resolution_ends_each_interval_after_one_hour(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The last interval ends one resolution step after its start."""
    schedule = await fetch(hass, aioclient_mock, fixture_text("hourly_day.json"))

    assert schedule.status is ScheduleStatus.COMPLETE
    assert len(schedule.intervals) == 24
    first, last = schedule.intervals[0], schedule.intervals[-1]
    assert (first.start, first.end, first.price) == (
        datetime(2026, 12, 6, 23, tzinfo=UTC),
        datetime(2026, 12, 7, 0, tzinfo=UTC),
        Decimal("0.06"),
    )
    assert (last.start, last.end, last.price) == (
        datetime(2026, 12, 7, 22, tzinfo=UTC),
        datetime(2026, 12, 7, 23, tzinfo=UTC),
        Decimal("0.083"),
    )


async def test_intervals_outside_the_delivery_day_are_dropped(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Neighbouring days in the response never leak into the schedule."""
    document = json.loads(fixture_text("complete_day.json"))
    body = mutated(
        "complete_day.json",
        # 22:45 UTC the previous evening, and midnight Berlin of the next day.
        unix_seconds=[1796597100, *document["unix_seconds"], 1796684400],
        price=[1.0, *document["price"], 2.0],
    )

    schedule = await fetch(hass, aioclient_mock, body)

    assert schedule.status is ScheduleStatus.COMPLETE
    assert len(schedule.intervals) == 96
    assert schedule.intervals[0].start == datetime(2026, 12, 6, 23, tzinfo=UTC)
    assert schedule.intervals[-1].end == datetime(2026, 12, 7, 23, tzinfo=UTC)


async def test_unpublished_day_is_no_data(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Energy-Charts answers 404 "no content available" before it has the day."""
    schedule = await fetch(hass, aioclient_mock, "no content available", status=404)

    assert schedule.status is ScheduleStatus.NO_DATA
    assert schedule.currency is None
    assert schedule.intervals == ()
    assert schedule.start == datetime(2026, 12, 6, 23, tzinfo=UTC)
    assert schedule.end == datetime(2026, 12, 7, 23, tzinfo=UTC)
    assert aioclient_mock.call_count == 1


@pytest.mark.parametrize(
    ("retry_after", "expected"),
    [
        ("1200.1", 1201),
        ("90", 90),
        ("1", 60),
        (None, 60),
        ("NaN", 60),
        ("invalid", 60),
        ("-5", 60),
    ],
)
async def test_rate_limit_carries_safe_retry_after(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    retry_after: str | None,
    expected: int,
) -> None:
    """HTTP 429 raises the rate-limit error and is never retried in the refresh."""
    headers = {} if retry_after is None else {"Retry-After": retry_after}

    with pytest.raises(PriceRateLimitError) as raised:
        await fetch(hass, aioclient_mock, "slow down", status=429, headers=headers)

    assert raised.value.retry_after == expected
    assert aioclient_mock.call_count == 1


async def test_rate_limit_http_date_is_preserved(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """An absolute retry date yields the actual requested delay."""
    with (
        freeze_time("2026-12-07T00:00:00Z"),
        pytest.raises(PriceRateLimitError) as raised,
    ):
        await fetch(
            hass,
            aioclient_mock,
            "slow down",
            status=429,
            headers={"Retry-After": "Mon, 07 Dec 2026 00:20:00 GMT"},
        )

    assert raised.value.retry_after == 1200


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (500, PriceServerError),
        (503, PriceServerError),
        (400, PriceRequestError),
        (401, PriceRequestError),
        (403, PriceRequestError),
        (302, PriceRequestError),
    ],
)
async def test_http_errors_raise_matching_source_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    status: int,
    error: type[PriceSourceError],
) -> None:
    """HTTP failures raise the neutral error without upstream content."""
    with pytest.raises(error) as raised:
        await fetch(hass, aioclient_mock, "<html>upstream detail</html>", status=status)

    assert type(raised.value) is error
    assert "upstream detail" not in str(raised.value)
    assert aioclient_mock.call_count == 1


async def test_other_not_found_is_a_rejected_request(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Only the documented empty answer counts as an unpublished day."""
    with pytest.raises(PriceRequestError):
        await fetch(hass, aioclient_mock, "<html>gone</html>", status=404)


@pytest.mark.parametrize(
    "exception",
    [TimeoutError(), aiohttp.ClientConnectionError(), aiohttp.ClientPayloadError()],
)
async def test_timeouts_and_transport_failures_are_communication_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    exception: Exception,
) -> None:
    """Transport failures raise the communication error."""
    with pytest.raises(PriceCommunicationError):
        await fetch(hass, aioclient_mock, "", exc=exception)


def _document(**changes: object) -> str:
    return mutated("hourly_day.json", **changes)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param("<html>not json</html>", id="not-json"),
        pytest.param("", id="empty"),
        pytest.param("[1, 2]", id="array"),
        pytest.param('{"unit": "EUR / MWh"}', id="missing-series"),
        pytest.param(_document(unit="EUR / kWh"), id="other-unit"),
        pytest.param(_document(unit=None), id="no-unit"),
        pytest.param(_document(price=[60]), id="length-mismatch"),
        pytest.param(_document(unix_seconds="x", price="y"), id="series-not-lists"),
        pytest.param(_document(price=["60", *[61] * 23]), id="price-as-string"),
        pytest.param(_document(price=[True, *[61] * 23]), id="price-as-boolean"),
        pytest.param(
            '{"unit": "EUR / MWh", "unix_seconds": [1796598000, 1796601600],'
            ' "price": [NaN, 61]}',
            id="nan-price",
        ),
        pytest.param(
            _document(
                unix_seconds=[1796598000.5, *range(1796601600, 1796684000, 3600)]
            ),
            id="fractional-start",
        ),
        pytest.param(
            _document(unix_seconds=[1796601600, 1796598000, *[1796605200] * 22]),
            id="unsorted-starts",
        ),
        pytest.param(
            _document(unix_seconds=[1796598000, 1796598000], price=[60, 61]),
            id="duplicate-starts",
        ),
        pytest.param(
            _document(unix_seconds=[1796598000, 1796599200], price=[60, 61]),
            id="twenty-minute-resolution",
        ),
        pytest.param(
            _document(unix_seconds=[1796598000, 1796601600, 1796606000], price=[1] * 3),
            id="irregular-spacing",
        ),
        pytest.param(
            _document(unix_seconds=[1796598000], price=[60]), id="resolution-unknown"
        ),
        pytest.param(
            _document(unix_seconds=[1796680800, 1796683500], price=[1, 2]),
            id="interval-crosses-the-day-end",
        ),
    ],
)
async def test_malformed_data_is_invalid_data(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, body: str
) -> None:
    """Responses that cannot be read as verified prices raise invalid data."""
    with pytest.raises(PriceInvalidDataError) as raised:
        await fetch(hass, aioclient_mock, body)

    assert type(raised.value) is PriceInvalidDataError


async def test_oversized_response_is_invalid_data(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A response beyond the size cap is rejected without being parsed."""
    with pytest.raises(PriceInvalidDataError):
        await fetch(hass, aioclient_mock, " " * (5 * 1024 * 1024 + 1))


async def test_unsupported_zone_is_a_programming_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Only DE-LU is served, and nothing is requested for another zone."""
    client = EnergyChartsPriceClient(async_get_clientsession(hass))
    other = replace(DE_LU, code="NL", eic="10YNL----------L")

    with pytest.raises(ValueError, match="Unsupported zone"):
        await client.async_fetch_day(other, DAY)

    assert aioclient_mock.call_count == 0
