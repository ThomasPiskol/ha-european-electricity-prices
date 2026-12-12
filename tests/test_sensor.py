"""Verify current-price interval behavior."""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from freezegun import freeze_time
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er

from custom_components.grid_price.const import CONF_AUCTION
from custom_components.grid_price.price_client import EntsoeCommunicationError
from custom_components.grid_price.price_models import (
    DE_LU,
    PriceInterval,
    PriceSchedule,
    ScheduleStatus,
)
from custom_components.grid_price.price_stats import next_change
from custom_components.grid_price.sensor import PRICE_DESCRIPTION, GridPriceSensor

from .conftest import (
    TODAY,
    TOMORROW,
    advance,
    day_schedule,
    setup_entry,
)

if TYPE_CHECKING:
    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from .conftest import FakeUpstream


def test_sensor_switches_at_exact_interval_boundary() -> None:
    """The current sensor advances at the end/start boundary without a fetch."""
    start = datetime(2026, 12, 6, 23, tzinfo=UTC)
    first_end = datetime(2026, 12, 7, 0, tzinfo=UTC)
    first = PriceInterval(start, first_end, Decimal("0.10"))
    next_start = first_end
    next_interval = PriceInterval(
        next_start, next_start.replace(hour=1), Decimal("0.20")
    )
    schedule = PriceSchedule(
        DE_LU,
        start.astimezone(DE_LU.timezone).date(),
        start,
        start.replace(hour=23),
        "EUR",
        ScheduleStatus.COMPLETE,
        (first, next_interval),
    )
    entry = SimpleNamespace(entry_id="entry", unique_id=DE_LU.eic, domain="grid_price")
    coordinator = SimpleNamespace(config_entry=entry, data=(schedule,))

    sensor = GridPriceSensor(coordinator, PRICE_DESCRIPTION)

    with freeze_time("2026-12-07T00:00:00Z"):
        assert sensor.native_value == 0.20

    with freeze_time("2026-12-07T01:00:00Z"):
        assert sensor.native_value is None


@pytest.mark.parametrize(
    ("options", "auction"),
    [({}, "sdac"), ({CONF_AUCTION: "exaa"}, "exaa")],
)
async def test_price_sensor_names_its_auction(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
    options: dict[str, Any],
    auction: str,
) -> None:
    """Users can see which day-ahead auction the price comes from."""
    hass.config_entries.async_update_entry(entry, options=options)
    await setup_entry(hass, entry)

    current = hass.states.get("sensor.grid_price_current_price")
    assert current.attributes["auction"] == auction


NEXT = "sensor.grid_price_next_price"
MINIMUM = "sensor.grid_price_minimum_price_today"
MAXIMUM = "sensor.grid_price_maximum_price_today"
AVERAGE = "sensor.grid_price_average_price_today"
SCALARS = (NEXT, MINIMUM, MAXIMUM, AVERAGE)


def value(hass: HomeAssistant, entity_id: str) -> float | None:
    """Return a numeric state, or None while unavailable."""
    state = hass.states.get(entity_id)
    assert state is not None
    return None if state.state == STATE_UNAVAILABLE else float(state.state)


def delivery_day(day: date) -> tuple[datetime, datetime]:
    """Return the UTC bounds of a Berlin delivery day."""
    return (
        datetime.combine(day, time.min, DE_LU.timezone).astimezone(UTC),
        datetime.combine(day + timedelta(days=1), time.min, DE_LU.timezone).astimezone(
            UTC
        ),
    )


def schedule_of(day: date, *runs: tuple[timedelta, str]) -> PriceSchedule:
    """Build a complete day from consecutive (duration, price) runs."""
    start, end = delivery_day(day)
    intervals = []
    cursor = start
    for duration, price in runs:
        intervals.append(PriceInterval(cursor, cursor + duration, Decimal(price)))
        cursor += duration
    assert cursor == end
    return PriceSchedule(
        DE_LU, day, start, end, "EUR", ScheduleStatus.COMPLETE, tuple(intervals)
    )


def mixed_resolution_day(
    day: date, first: str = "0.1", rest: str = "-0.05"
) -> PriceSchedule:
    """Cover a day with one first hour and 92 quarter-hours: 93 points."""
    start, end = delivery_day(day)
    intervals = [PriceInterval(start, start + timedelta(hours=1), Decimal(first))]
    cursor = start + timedelta(hours=1)
    while cursor < end:
        intervals.append(
            PriceInterval(cursor, cursor + timedelta(minutes=15), Decimal(rest))
        )
        cursor += timedelta(minutes=15)
    return PriceSchedule(
        DE_LU, day, start, end, "EUR", ScheduleStatus.COMPLETE, tuple(intervals)
    )


async def test_daily_statistics_weight_by_duration_and_keep_signs(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """Min, max and mean of 93 mixed-length points are not a point average."""
    upstream.responses[TODAY] = mixed_resolution_day(TODAY)
    await setup_entry(hass, entry)

    assert value(hass, MINIMUM) == -0.05
    assert value(hass, MAXIMUM) == 0.1
    assert value(hass, AVERAGE) == pytest.approx(-0.04375, abs=1e-12)
    for entity_id in (NEXT, MINIMUM, MAXIMUM, AVERAGE):
        attributes = hass.states.get(entity_id).attributes
        assert not any(isinstance(v, (list, tuple, dict)) for v in attributes.values())


async def test_scalar_entities_have_stable_unique_identity(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Registry identity is entry, market and key, so it survives restarts."""
    await setup_entry(hass, entry)
    registry = er.async_get(hass)

    ids = {entity_id: registry.async_get(entity_id).unique_id for entity_id in SCALARS}

    assert ids == {
        NEXT: f"{entry.entry_id}-{entry.unique_id}-next_price",
        MINIMUM: f"{entry.entry_id}-{entry.unique_id}-today_minimum_price",
        MAXIMUM: f"{entry.entry_id}-{entry.unique_id}-today_maximum_price",
        AVERAGE: f"{entry.entry_id}-{entry.unique_id}-today_average_price",
    }


async def test_next_price_is_the_contiguous_following_interval(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Next advances one interval at a time without asking upstream again."""
    upstream.responses[TODAY] = mixed_resolution_day(TODAY, first="0.1", rest="0.2")
    await setup_entry(hass, entry)
    assert value(hass, NEXT) == 0.2
    upstream.calls.clear()

    await advance(hass, clock, timedelta(minutes=15))

    assert value(hass, NEXT) == 0.2
    assert upstream.calls == []


async def test_partial_day_has_no_statistics_and_a_gap_has_no_next_price(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """Partial coverage is not summarized and next never skips to a later record."""
    upstream.responses[TODAY] = day_schedule(TODAY, status=ScheduleStatus.PARTIAL)
    upstream.responses[TOMORROW] = day_schedule(TOMORROW)
    await setup_entry(hass, entry)

    # Partial coverage ends at 13:00 UTC; the current interval is its last.
    assert value(hass, "sensor.grid_price_current_price") == 0.10
    assert value(hass, NEXT) is None
    for entity_id in (MINIMUM, MAXIMUM, AVERAGE):
        assert value(hass, entity_id) is None


@pytest.mark.parametrize(
    "time_zone", ["Europe/Berlin", "Pacific/Auckland", "America/Los_Angeles"]
)
async def test_scalars_roll_over_at_berlin_midnight_offline(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
    time_zone: str,
) -> None:
    """At Berlin midnight cached tomorrow becomes today, whatever the host zone."""
    await hass.config.async_set_time_zone(time_zone)
    upstream.responses[TODAY] = schedule_of(
        TODAY, (timedelta(hours=23), "0.10"), (timedelta(hours=1), "0.15")
    )
    upstream.responses[TOMORROW] = mixed_resolution_day(TOMORROW, "0.30", "0.40")
    clock.move_to(datetime(2026, 12, 7, 22, 30, tzinfo=UTC))
    await setup_entry(hass, entry)
    assert value(hass, NEXT) == 0.30
    assert value(hass, MINIMUM) == 0.10
    assert value(hass, MAXIMUM) == 0.15

    upstream.fail_all(EntsoeCommunicationError("offline"))
    await advance(hass, clock, timedelta(minutes=30))

    assert value(hass, "sensor.grid_price_current_price") == 0.30
    assert value(hass, NEXT) == 0.40
    assert value(hass, MINIMUM) == 0.30
    assert value(hass, MAXIMUM) == 0.40


async def test_statistics_cover_a_25_hour_daylight_saving_day(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """The mean spans every elapsed hour of a repeated-hour delivery day."""
    today, tomorrow = date(2026, 10, 25), date(2026, 10, 26)
    hour = timedelta(hours=1)
    upstream.responses = {
        today: schedule_of(today, (hour, "1.00"), (24 * hour, "0.00")),
        tomorrow: schedule_of(tomorrow, (24 * hour, "0.50")),
    }
    clock.move_to(datetime(2026, 10, 25, 12, 0, tzinfo=UTC))
    await setup_entry(hass, entry)

    assert value(hass, AVERAGE) == pytest.approx(1 / 25)


@pytest.mark.parametrize(
    ("now", "midnight"),
    [
        (datetime(2026, 12, 7, 10, tzinfo=UTC), datetime(2026, 12, 7, 23, tzinfo=UTC)),
        (
            datetime(2026, 10, 25, 12, tzinfo=UTC),
            datetime(2026, 10, 25, 23, tzinfo=UTC),
        ),
        (datetime(2027, 3, 28, 12, tzinfo=UTC), datetime(2027, 3, 28, 22, tzinfo=UTC)),
    ],
)
def test_without_coverage_entities_still_wake_at_berlin_midnight(
    now: datetime, midnight: datetime
) -> None:
    """Tomorrow identity changes at Berlin midnight, also on 25 and 23 hour days."""
    assert next_change((), now) == midnight
