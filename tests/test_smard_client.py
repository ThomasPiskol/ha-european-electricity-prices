"""Verify SMARD price schedules at the HTTP boundary with recorded responses."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

import aiohttp
import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.german_electricity_prices.price_models import (
    DE_LU,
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
from custom_components.german_electricity_prices.smard_client import SmardPriceClient

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.test_util.aiohttp import (
        AiohttpClientMocker,
    )

FIXTURES = Path(__file__).parent / "fixtures" / "smard"
BASE = "https://www.smard.de/app/chart_data/4169/DE-LU"
INDEX_URL = f"{BASE}/index_quarterhour.json"
# Fixture prices are synthetic: slot i of a day is 100 + 0.25 * i EUR/MWh, with
# -5.5 EUR/MWh at slot 3. Weekly files start at Monday 00:00 Berlin.
WEEK_2026_12_14 = 1797202800000
WEEK_2026_10_19 = 1792360800000
WEEK_2027_03_22 = 1805670000000


def week_url(timestamp: int) -> str:
    """Return the URL of the weekly file that starts at a millisecond timestamp."""
    return f"{BASE}/4169_DE-LU_quarterhour_{timestamp}.json"


def fixture(name: str) -> str:
    """Read a recorded SMARD response."""
    return (FIXTURES / name).read_text()


@pytest.fixture
def client(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> SmardPriceClient:
    """Create a client whose HTTP session answers only from the mocker."""
    del aioclient_mock
    return SmardPriceClient(async_get_clientsession(hass))


async def test_complete_day_becomes_quarter_hour_prices_in_eur_per_kwh(
    client: SmardPriceClient, aioclient_mock: AiohttpClientMocker
) -> None:
    """A fully published day is a complete schedule of 96 quarter hours."""
    aioclient_mock.get(INDEX_URL, text=fixture("index.json"))
    aioclient_mock.get(week_url(WEEK_2026_12_14), text=fixture("week_2026-12-14.json"))

    schedule = await client.async_fetch_day(DE_LU, date(2026, 12, 14))

    assert schedule.status is ScheduleStatus.COMPLETE
    assert schedule.currency == "EUR"
    assert schedule.delivery_date == date(2026, 12, 14)
    assert schedule.start == datetime(2026, 12, 13, 23, tzinfo=UTC)
    assert schedule.end == datetime(2026, 12, 14, 23, tzinfo=UTC)
    assert len(schedule.intervals) == 96
    first, _, _, negative, _, slot_five = schedule.intervals[:6]
    assert first.start == datetime(2026, 12, 13, 23, 0, tzinfo=UTC)
    assert first.end == datetime(2026, 12, 13, 23, 15, tzinfo=UTC)
    assert first.price == Decimal("0.1")
    assert negative.price == Decimal("-0.0055")
    assert slot_five.price == Decimal("0.10125")
    last = schedule.intervals[-1]
    assert last.start == datetime(2026, 12, 14, 22, 45, tzinfo=UTC)
    assert last.end == schedule.end
    assert last.price == Decimal("0.12375")


async def test_source_identity_and_attribution(client: SmardPriceClient) -> None:
    """The source names itself and credits Bundesnetzagentur."""
    assert client.data_source is DataSource.SMARD
    assert client.attribution == "Data: Bundesnetzagentur | SMARD.de, CC BY 4.0"


async def test_nulls_are_gaps_in_a_partial_schedule(
    client: SmardPriceClient, aioclient_mock: AiohttpClientMocker
) -> None:
    """Eight null quarter hours leave 88 known intervals and a visible gap."""
    aioclient_mock.get(INDEX_URL, text=fixture("index.json"))
    aioclient_mock.get(week_url(WEEK_2026_12_14), text=fixture("week_2026-12-14.json"))

    schedule = await client.async_fetch_day(DE_LU, date(2026, 12, 15))

    assert schedule.status is ScheduleStatus.PARTIAL
    assert schedule.currency == "EUR"
    assert len(schedule.intervals) == 88
    # Slots 40 to 47 are null, from 10:00 to 12:00 Berlin (09:00 to 11:00 UTC).
    gap_start = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)
    before, after = schedule.intervals[39], schedule.intervals[40]
    assert before.end == gap_start
    assert after.start == gap_start + timedelta(hours=2)
    assert before.price == Decimal("0.10975")
    assert after.price == Decimal("0.11200")


async def test_day_with_only_nulls_is_missing(
    client: SmardPriceClient, aioclient_mock: AiohttpClientMocker
) -> None:
    """An unpublished day, padded with nulls, has no data and no zero prices."""
    aioclient_mock.get(INDEX_URL, text=fixture("index.json"))
    aioclient_mock.get(week_url(WEEK_2026_12_14), text=fixture("week_2026-12-14.json"))

    schedule = await client.async_fetch_day(DE_LU, date(2026, 12, 16))

    assert schedule.status is ScheduleStatus.NO_DATA
    assert schedule.currency is None
    assert schedule.intervals == ()
    assert schedule.start == datetime(2026, 12, 15, 23, tzinfo=UTC)
    assert schedule.end == datetime(2026, 12, 16, 23, tzinfo=UTC)


async def test_day_spanning_two_weekly_files_is_assembled_from_both(
    client: SmardPriceClient, aioclient_mock: AiohttpClientMocker
) -> None:
    """The index decides which weekly files cover the day, and both are read."""
    noon = 1797418800000  # 2026-12-16 12:00 Berlin
    aioclient_mock.get(INDEX_URL, text=fixture("index_split.json"))
    aioclient_mock.get(week_url(WEEK_2026_12_14), text=fixture("week_split_first.json"))
    aioclient_mock.get(week_url(noon), text=fixture("week_split_second.json"))

    schedule = await client.async_fetch_day(DE_LU, date(2026, 12, 16))

    assert schedule.status is ScheduleStatus.COMPLETE
    assert len(schedule.intervals) == 96
    # Slot 47 ends the first file; slot 48 starts the second.
    assert schedule.intervals[47].price == Decimal("0.11175")
    assert schedule.intervals[48].start == datetime(2026, 12, 16, 11, 0, tzinfo=UTC)
    assert schedule.intervals[48].price == Decimal("0.10000")
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == [
        INDEX_URL,
        week_url(WEEK_2026_12_14),
        week_url(noon),
    ]


@pytest.mark.parametrize(
    ("day", "week", "weekly_fixture", "count", "last_price"),
    [
        (date(2026, 10, 25), WEEK_2026_10_19, "week_2026-10-19.json", 100, "0.12475"),
        (date(2027, 3, 28), WEEK_2027_03_22, "week_2027-03-22.json", 92, "0.12275"),
    ],
)
async def test_daylight_saving_days_have_92_or_100_intervals(
    client: SmardPriceClient,
    aioclient_mock: AiohttpClientMocker,
    day: date,
    week: int,
    weekly_fixture: str,
    count: int,
    last_price: str,
) -> None:
    """Clock changes make a delivery day 23 or 25 hours long."""
    aioclient_mock.get(INDEX_URL, text=fixture("index.json"))
    aioclient_mock.get(week_url(week), text=fixture(weekly_fixture))

    schedule = await client.async_fetch_day(DE_LU, day)

    assert schedule.status is ScheduleStatus.COMPLETE
    assert len(schedule.intervals) == count
    assert schedule.end - schedule.start == timedelta(minutes=15 * count)
    assert schedule.intervals[-1].end == schedule.end
    assert schedule.intervals[-1].price == Decimal(last_price)


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (404, PriceRequestError),
        (500, PriceServerError),
        (503, PriceServerError),
    ],
)
@pytest.mark.parametrize("failing", ["index", "week"])
async def test_http_errors_raise_matching_source_errors(
    client: SmardPriceClient,
    aioclient_mock: AiohttpClientMocker,
    failing: str,
    status: int,
    error: type[PriceSourceError],
) -> None:
    """An error status from the index or a weekly file is a safe, neutral error."""
    index_status = status if failing == "index" else 200
    week_status = status if failing == "week" else 200
    aioclient_mock.get(INDEX_URL, text=fixture("index.json"), status=index_status)
    aioclient_mock.get(
        week_url(WEEK_2026_12_14),
        text=fixture("week_2026-12-14.json"),
        status=week_status,
    )

    with pytest.raises(error) as raised:
        await client.async_fetch_day(DE_LU, date(2026, 12, 14))

    assert type(raised.value) is error
    assert "smard.de" not in str(raised.value)


@pytest.mark.parametrize("failing", ["index", "week"])
@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({"Retry-After": "1200"}, 1200),
        ({"Retry-After": "1"}, 60),
        ({"Retry-After": "invalid"}, 60),
        ({}, 60),
    ],
)
async def test_rate_limit_carries_safe_retry_after(
    client: SmardPriceClient,
    aioclient_mock: AiohttpClientMocker,
    failing: str,
    headers: dict[str, str],
    expected: int,
) -> None:
    """HTTP 429 raises the rate-limit error with a bounded delay and no retry."""
    index_status = 429 if failing == "index" else 200
    week_status = 429 if failing == "week" else 200
    aioclient_mock.get(
        INDEX_URL, text=fixture("index.json"), status=index_status, headers=headers
    )
    aioclient_mock.get(
        week_url(WEEK_2026_12_14),
        text=fixture("week_2026-12-14.json"),
        status=week_status,
        headers=headers,
    )

    with pytest.raises(PriceRateLimitError) as raised:
        await client.async_fetch_day(DE_LU, date(2026, 12, 14))

    assert raised.value.retry_after == expected
    assert aioclient_mock.call_count == (1 if failing == "index" else 2)


@pytest.mark.parametrize("failing", ["index", "week"])
@pytest.mark.parametrize("exc", [TimeoutError(), aiohttp.ClientConnectionError()])
async def test_timeouts_and_transport_failures_are_communication_errors(
    client: SmardPriceClient,
    aioclient_mock: AiohttpClientMocker,
    failing: str,
    exc: Exception,
) -> None:
    """A request that cannot complete is reported without upstream detail."""
    aioclient_mock.get(
        INDEX_URL,
        text=fixture("index.json"),
        exc=exc if failing == "index" else None,
    )
    aioclient_mock.get(
        week_url(WEEK_2026_12_14),
        text=fixture("week_2026-12-14.json"),
        exc=exc if failing == "week" else None,
    )

    with pytest.raises(PriceCommunicationError):
        await client.async_fetch_day(DE_LU, date(2026, 12, 14))


async def test_malformed_json_is_invalid_data(
    client: SmardPriceClient, aioclient_mock: AiohttpClientMocker
) -> None:
    """A truncated weekly file is never read as prices."""
    aioclient_mock.get(INDEX_URL, text=fixture("index.json"))
    aioclient_mock.get(week_url(WEEK_2026_12_14), text=fixture("week_malformed.json"))

    with pytest.raises(PriceInvalidDataError):
        await client.async_fetch_day(DE_LU, date(2026, 12, 14))


@pytest.mark.parametrize(
    "weekly",
    [
        "[]",
        '{"series": "none"}',
        '{"series": [[1797202800000]]}',
        '{"series": [[1797202800000, "100.0"]]}',
        '{"series": [[1797202800000, true]]}',
        '{"series": [[1797202800001, 100.0]]}',
        '{"series": [[1797202800000, NaN]]}',
        '{"series": [[1797202800000, 100.0], [1797202800000, 100.0]]}',
    ],
)
async def test_unexpected_weekly_structure_is_invalid_data(
    client: SmardPriceClient, aioclient_mock: AiohttpClientMocker, weekly: str
) -> None:
    """Only a list of quarter-hour timestamp and number-or-null pairs is accepted."""
    aioclient_mock.get(INDEX_URL, text=fixture("index.json"))
    aioclient_mock.get(week_url(WEEK_2026_12_14), text=weekly)

    with pytest.raises(PriceInvalidDataError):
        await client.async_fetch_day(DE_LU, date(2026, 12, 14))


@pytest.mark.parametrize(
    "index", ["[]", '{"timestamps": "none"}', '{"timestamps": [1.5]}']
)
async def test_unexpected_index_structure_is_invalid_data(
    client: SmardPriceClient, aioclient_mock: AiohttpClientMocker, index: str
) -> None:
    """An index without a list of millisecond timestamps is unusable."""
    aioclient_mock.get(INDEX_URL, text=index)

    with pytest.raises(PriceInvalidDataError):
        await client.async_fetch_day(DE_LU, date(2026, 12, 14))


async def test_day_before_the_first_index_entry_is_invalid_data(
    client: SmardPriceClient, aioclient_mock: AiohttpClientMocker
) -> None:
    """A day before the first entry has no weekly file and never will."""
    aioclient_mock.get(INDEX_URL, text=fixture("index_before.json"))

    with pytest.raises(PriceInvalidDataError):
        await client.async_fetch_day(DE_LU, date(2020, 1, 6))


@pytest.mark.parametrize("day", [date(2026, 12, 21), date(2026, 12, 22)])
async def test_day_beyond_the_newest_week_is_not_published_yet(
    client: SmardPriceClient, aioclient_mock: AiohttpClientMocker, day: date
) -> None:
    """SMARD's index lacks next Monday's week until then: no data, not a failure."""
    aioclient_mock.get(INDEX_URL, text=fixture("index_newest_week.json"))

    schedule = await client.async_fetch_day(DE_LU, day)

    assert schedule.status is ScheduleStatus.NO_DATA
    assert schedule.intervals == ()
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == [INDEX_URL]
