"""Verify current-price interval behavior."""

import copy
import json
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

import pytest
from homeassistant.components.recorder.db_schema import MAX_STATE_ATTRS_BYTES
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er

from custom_components.german_electricity_prices.const import DOMAIN
from custom_components.german_electricity_prices.price_models import (
    DE_LU,
    PriceInterval,
    PriceSchedule,
    ScheduleStatus,
)
from custom_components.german_electricity_prices.price_source import (
    PriceCommunicationError,
)
from custom_components.german_electricity_prices.price_stats import next_change

from .conftest import (
    START,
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


CURRENT = "sensor.german_electricity_prices_current_price"
NEXT = "sensor.german_electricity_prices_next_price"
MINIMUM = "sensor.german_electricity_prices_minimum_price_today"
MAXIMUM = "sensor.german_electricity_prices_maximum_price_today"
AVERAGE = "sensor.german_electricity_prices_average_price_today"
GERMAN_CURRENT = "sensor.german_electricity_prices_aktueller_preis"
REFRESH_STATUS = "sensor.german_electricity_prices_entso_e_refresh_status"
LAST_REFRESH = "sensor.german_electricity_prices_entso_e_last_successful_refresh"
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
    assert value(hass, CURRENT) == 0.10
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

    upstream.fail_all(PriceCommunicationError("offline"))
    await advance(hass, clock, timedelta(minutes=30))

    assert value(hass, CURRENT) == 0.30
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


HORIZON = "sensor.german_electricity_prices_price_horizon"


def prices_of(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Return the price horizon sensor's prices attribute."""
    state = hass.states.get(HORIZON)
    assert state is not None
    return state.attributes["prices"]


async def test_price_horizon_lists_both_days_and_ends_with_the_schedule(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Complete days appear in action vocabulary, past intervals included."""
    await setup_entry(hass, entry)

    state = hass.states.get(HORIZON)
    assert state.state == "2026-12-08T23:00:00+00:00"
    prices = prices_of(hass)
    assert len(prices) == 48
    assert prices[0] == {
        "start": "2026-12-06T23:00:00+00:00",
        "end": "2026-12-07T00:00:00+00:00",
        "price": 0.1,
        "day_ahead_price": 0.1,
        "surcharges": {},
        "data_source": "entsoe",
    }
    assert prices[-1]["end"] == "2026-12-08T23:00:00+00:00"
    assert [p["start"] for p in prices] == sorted(p["start"] for p in prices)


async def test_price_horizon_stops_at_a_gap_but_lists_later_intervals(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """A later interval after a gap does not extend the horizon."""
    upstream.responses[TODAY] = day_schedule(TODAY, status=ScheduleStatus.PARTIAL)
    await setup_entry(hass, entry)

    assert hass.states.get(HORIZON).state == "2026-12-07T13:00:00+00:00"
    assert len(prices_of(hass)) == 14 + 24


async def test_price_horizon_is_unknown_but_available_without_current_interval(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """With a gap at the present the state is unknown, the attribute stays."""
    upstream.responses[TODAY] = day_schedule(TODAY, status=ScheduleStatus.PARTIAL)
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.NO_DATA)
    clock.move_to(datetime(2026, 12, 7, 14, tzinfo=UTC))
    await setup_entry(hass, entry)

    state = hass.states.get(HORIZON)
    assert state.state == "unknown"
    assert len(state.attributes["prices"]) == 14


async def test_price_horizon_without_any_cached_interval(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """No_data days contribute nothing; the attribute is an empty list."""
    upstream.responses[TODAY] = day_schedule(TODAY, status=ScheduleStatus.NO_DATA)
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.NO_DATA)
    await setup_entry(hass, entry)

    state = hass.states.get(HORIZON)
    assert state.state == "unknown"
    assert state.attributes["prices"] == []


async def test_price_horizon_rolls_over_at_berlin_midnight_offline(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Yesterday's intervals leave the attribute at midnight without a fetch."""
    clock.move_to(datetime(2026, 12, 7, 22, 30, tzinfo=UTC))
    await setup_entry(hass, entry)
    assert len(prices_of(hass)) == 48

    upstream.fail_all(PriceCommunicationError("offline"))
    upstream.calls.clear()
    await advance(hass, clock, timedelta(minutes=30))

    prices = prices_of(hass)
    assert len(prices) == 24
    assert prices[0]["start"] == "2026-12-07T23:00:00+00:00"
    assert hass.states.get(HORIZON).state == "2026-12-08T23:00:00+00:00"


async def test_price_horizon_describes_itself_and_keeps_prices_out_of_history(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """The sensor is a plain enabled timestamp and its list is unrecorded."""
    await setup_entry(hass, entry)

    registered = er.async_get(hass).async_get(HORIZON)
    state = hass.states.get(HORIZON)
    assert registered.disabled_by is None
    assert registered.entity_category is None
    assert state.attributes["device_class"] == "timestamp"
    assert "prices" in state.state_info["unrecorded_attributes"]


async def test_only_the_current_price_has_long_term_statistics(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Home Assistant compiles statistics for the current price alone."""
    await setup_entry(hass, entry)

    assert hass.states.get(CURRENT).attributes["state_class"] == "measurement"
    for entity_id in (NEXT, MINIMUM, MAXIMUM, AVERAGE, HORIZON):
        assert "state_class" not in hass.states.get(entity_id).attributes


async def test_price_sensors_pass_home_assistants_class_validation(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The price sensors combine device class, state class and unit validly."""
    await setup_entry(hass, entry)

    current = hass.states.get(CURRENT).attributes
    assert "device_class" not in current
    assert current["state_class"] == "measurement"
    assert current["unit_of_measurement"] == "EUR/kWh"
    assert "impossible considering device class" not in caplog.text


async def test_german_system_names_new_entities_in_german(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """A new entry on a German system gets German names and entity IDs."""
    hass.config.language = "de"
    await setup_entry(hass, entry)

    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}-{entry.unique_id}-current_price"
    )
    assert entity_id == GERMAN_CURRENT
    state = hass.states.get(entity_id)
    assert state.name == "German Electricity Prices Aktueller Preis"
    assert registry.async_get(entity_id).device_id is not None


async def test_registered_entity_keeps_its_entity_id_in_a_german_system(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Entities registered in English keep their ID after the language changes."""
    await setup_entry(hass, entry)
    assert hass.states.get(CURRENT) is not None

    hass.config.language = "de"
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    assert registry.async_get(CURRENT).unique_id.endswith("-current_price")
    assert registry.async_get(GERMAN_CURRENT) is None
    assert hass.states.get(CURRENT).name == (
        "German Electricity Prices Aktueller Preis"
    )


NETWORK = {"name": "Network", "kind": "fixed", "value": "0.12", "absolute": False}
STROMSTEUER = {
    "name": "Stromsteuer",
    "kind": "fixed",
    "value": "0.0205",
    "absolute": False,
}
VAT = {
    "name": "VAT",
    "kind": "percent_of_subtotal",
    "value": "0.19",
    "absolute": False,
}


async def test_current_and_next_price_report_the_dynamic_tariff(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """0.0841 EUR/kWh plus 12 ct, 2.05 ct and 19 % VAT is 0.267274 EUR/kWh."""
    upstream.responses[TODAY] = day_schedule(TODAY, "0.0841")
    hass.config_entries.async_update_entry(
        entry, options={"surcharges": [NETWORK, STROMSTEUER, VAT]}
    )
    await setup_entry(hass, entry)

    assert value(hass, CURRENT) == 0.267274
    assert value(hass, NEXT) == 0.267274


async def test_daily_statistics_are_taken_over_the_dynamic_tariffs(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """
    A percentage of the absolute price reverses the order of cheap hours.

    Day-ahead prices for 8 h each: -0.10, -0.02 and 0.05. Surcharge: +150 % of
    the absolute day-ahead price, giving 0.05, 0.01 and 0.125. The minimum
    comes from the interval that was not the cheapest day-ahead, and the mean
    is (0.05 + 0.01 + 0.125) / 3 = 0.0616666...
    """
    eight = timedelta(hours=8)
    upstream.responses[TODAY] = schedule_of(
        TODAY, (eight, "-0.10"), (eight, "-0.02"), (eight, "0.05")
    )
    hass.config_entries.async_update_entry(
        entry,
        options={
            "surcharges": [
                {
                    "name": "Margin",
                    "kind": "percent_of_day_ahead",
                    "value": "1.5",
                    "absolute": True,
                }
            ]
        },
    )
    await setup_entry(hass, entry)

    assert value(hass, MINIMUM) == 0.01
    assert value(hass, MAXIMUM) == 0.125
    assert value(hass, AVERAGE) == 0.061667


async def test_negative_day_ahead_price_gets_a_negative_vat_amount(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """-0.05 EUR/kWh with 19 % VAT is -0.0595: nothing is clamped."""
    upstream.responses[TODAY] = day_schedule(TODAY, "-0.05")
    hass.config_entries.async_update_entry(entry, options={"surcharges": [VAT]})
    await setup_entry(hass, entry)

    assert value(hass, CURRENT) == -0.0595
    assert value(hass, MINIMUM) == -0.0595


@pytest.mark.parametrize(
    ("day_ahead", "expected"),
    [
        # 0.01234 * 1.19 = 0.0146846; the seventh decimal rounds the sixth up.
        ("0.01234", 0.014685),
        # 0.00001 * 1.05 = 0.0000105, an exact tie, which rounds up.
        ("0.00001", 0.000011),
        # The same tie below zero rounds away from zero.
        ("-0.00001", -0.000011),
    ],
)
async def test_reported_prices_are_rounded_to_six_decimal_places(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    day_ahead: str,
    expected: float,
) -> None:
    """Every reported tariff has at most six decimal places."""
    upstream.responses[TODAY] = day_schedule(TODAY, day_ahead)
    percent = {**VAT, "value": "0.05"} if day_ahead != "0.01234" else VAT
    hass.config_entries.async_update_entry(entry, options={"surcharges": [percent]})
    await setup_entry(hass, entry)

    for entity_id in (CURRENT, NEXT, MINIMUM, MAXIMUM, AVERAGE):
        assert value(hass, entity_id) == expected


async def test_changed_surcharges_recalculate_every_cached_interval_offline(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """A reload reprices earlier intervals too and never asks ENTSO-E."""
    upstream.responses[TODAY] = schedule_of(
        TODAY, (timedelta(hours=6), "0.05"), (timedelta(hours=18), "0.10")
    )
    await setup_entry(hass, entry)
    assert value(hass, MINIMUM) == 0.05
    cache_key = f"german_electricity_prices.{entry.entry_id}.entsoe"
    cached = copy.deepcopy(hass_storage[cache_key]["data"]["schedules"])
    upstream.calls.clear()

    hass.config_entries.async_update_entry(
        entry,
        options={"surcharges": [{"name": "Fee", "kind": "fixed", "value": "0.07"}]},
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert value(hass, CURRENT) == 0.17
    assert value(hass, MINIMUM) == 0.12
    assert value(hass, MAXIMUM) == 0.17
    assert upstream.calls == []
    assert hass_storage[cache_key]["data"]["schedules"] == cached
    assert hass.states.get(REFRESH_STATUS).state == "ok"
    assert hass.states.get(LAST_REFRESH).state == START.isoformat()


WORKED_BREAKDOWN = {
    "price": 0.267274,
    "day_ahead_price": 0.0841,
    "surcharges": {"Network": 0.12, "Stromsteuer": 0.0205, "VAT": 0.042674},
}


async def test_prices_attribute_holds_the_breakdown_of_every_interval(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """Each record shows the T-01 worked example, and the parts add up."""
    upstream.responses[TODAY] = day_schedule(TODAY, "0.0841")
    hass.config_entries.async_update_entry(
        entry, options={"surcharges": [NETWORK, STROMSTEUER, VAT]}
    )
    await setup_entry(hass, entry)

    first = prices_of(hass)[0]
    assert first == {
        "start": "2026-12-06T23:00:00+00:00",
        "end": "2026-12-07T00:00:00+00:00",
        **WORKED_BREAKDOWN,
        "data_source": "entsoe",
    }
    assert list(first["surcharges"]) == ["Network", "Stromsteuer", "VAT"]
    for record in prices_of(hass):
        total = record["day_ahead_price"] + sum(record["surcharges"].values())
        assert total == pytest.approx(record["price"], abs=1e-6)


async def test_current_price_attributes_show_the_breakdown_of_its_interval(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """Negative day-ahead -0.05 with 19 % VAT: the VAT amount is negative."""
    upstream.responses[TODAY] = day_schedule(TODAY, "-0.05")
    hass.config_entries.async_update_entry(entry, options={"surcharges": [VAT]})
    await setup_entry(hass, entry)

    attributes = hass.states.get(CURRENT).attributes
    assert "auction" not in attributes
    assert attributes["day_ahead_price"] == -0.05
    assert attributes["surcharges"] == {"VAT": -0.0095}
    assert value(hass, CURRENT) == -0.0595


async def test_current_price_without_surcharges_has_an_empty_mapping(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """With no surcharges the price equals the day-ahead price."""
    await setup_entry(hass, entry)

    attributes = hass.states.get(CURRENT).attributes
    assert attributes["day_ahead_price"] == value(hass, CURRENT) == 0.1
    assert attributes["surcharges"] == {}


async def test_breakdown_attributes_are_absent_without_a_current_interval(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """The unavailable current price sensor shows no stale breakdown."""
    upstream.responses[TODAY] = day_schedule(TODAY, status=ScheduleStatus.PARTIAL)
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.NO_DATA)
    clock.move_to(datetime(2026, 12, 7, 14, tzinfo=UTC))
    await setup_entry(hass, entry)

    state = hass.states.get(CURRENT)
    assert state.state == STATE_UNAVAILABLE
    assert "day_ahead_price" not in state.attributes
    assert "surcharges" not in state.attributes


async def test_twenty_long_surcharge_names_fit_the_recorder_limit(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """The recorded current price attributes stay below its 16 KB limit."""
    names = [f"Surcharge {number:02} " + "x" * 90 for number in range(20)]
    hass.config_entries.async_update_entry(
        entry,
        options={
            "surcharges": [
                {"name": name, "kind": "fixed", "value": "0.0123456"} for name in names
            ]
        },
    )
    await setup_entry(hass, entry)

    state = hass.states.get(CURRENT)
    recorded = {
        key: item
        for key, item in state.attributes.items()
        if key not in state.state_info["unrecorded_attributes"]
    }
    assert len(json.dumps(recorded)) < MAX_STATE_ATTRS_BYTES
    assert "prices" in hass.states.get(HORIZON).state_info["unrecorded_attributes"]


LEVY = {
    "name": "Levy",
    "kind": "fixed",
    "value": "0.07",
    "schedule": [{"effective_date": "2026-12-08", "value": "0.02"}],
}


async def test_current_and_next_price_switch_at_berlin_midnight(
    hass: HomeAssistant,
    clock: FrozenDateTimeFactory,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Day-ahead 0.10 plus a levy of 0.07, or 0.02 from 2026-12-08: 0.17, 0.12."""
    hass.config_entries.async_update_entry(entry, options={"surcharges": [LEVY]})
    await setup_entry(hass, entry)
    assert value(hass, CURRENT) == 0.17

    await advance(hass, clock, timedelta(hours=10))  # 23:30 in Berlin
    assert value(hass, CURRENT) == 0.17
    assert value(hass, NEXT) == 0.12

    await advance(hass, clock, timedelta(hours=1))  # 00:30 on 2026-12-08
    assert value(hass, CURRENT) == 0.12
    assert hass.states.get(CURRENT).attributes["surcharges"] == {"Levy": 0.02}


async def test_daily_statistics_use_the_values_effective_on_that_day(
    hass: HomeAssistant,
    clock: FrozenDateTimeFactory,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """
    A margin of 0 % becomes +150 % of the absolute day-ahead price on 2026-12-08.

    Day-ahead prices for 8 h each on that day: -0.10, -0.02 and 0.05, giving
    the tariffs 0.05, 0.01 and 0.125 and the mean (0.05 + 0.01 + 0.125) / 3.
    """
    eight = timedelta(hours=8)
    upstream.responses[TOMORROW] = schedule_of(
        TOMORROW, (eight, "-0.10"), (eight, "-0.02"), (eight, "0.05")
    )
    margin = {
        "name": "Margin",
        "kind": "percent_of_day_ahead",
        "value": "0",
        "absolute": True,
        "schedule": [{"effective_date": "2026-12-08", "value": "1.5"}],
    }
    hass.config_entries.async_update_entry(entry, options={"surcharges": [margin]})
    await setup_entry(hass, entry)
    assert (value(hass, MINIMUM), value(hass, MAXIMUM)) == (0.10, 0.10)

    await advance(hass, clock, timedelta(days=1))

    assert value(hass, MINIMUM) == 0.01
    assert value(hass, MAXIMUM) == 0.125
    assert value(hass, AVERAGE) == 0.061667


async def test_price_horizon_applies_each_days_values_on_a_daylight_saving_day(
    hass: HomeAssistant,
    clock: FrozenDateTimeFactory,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """Clocks go forward on 2027-03-28; its 23 hours all use the scheduled value."""
    today, tomorrow = date(2027, 3, 27), date(2027, 3, 28)
    hour = timedelta(hours=1)
    upstream.responses = {
        today: schedule_of(today, *[(hour, "0.10")] * 24),
        tomorrow: schedule_of(tomorrow, *[(hour, "0.10")] * 23),
    }
    clock.move_to(datetime(2027, 3, 27, 22, 30, tzinfo=UTC))  # 23:30 in Berlin
    levy = {
        **LEVY,
        "schedule": [{"effective_date": "2027-03-28", "value": "0.02"}],
    }
    hass.config_entries.async_update_entry(entry, options={"surcharges": [levy]})
    await setup_entry(hass, entry)

    assert value(hass, CURRENT) == 0.17
    assert value(hass, NEXT) == 0.12
    levies = [record["surcharges"]["Levy"] for record in prices_of(hass)]
    assert levies == [0.07] * 24 + [0.02] * 23
