"""Verify setup, offline restart, storage and cleanup through Home Assistant."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers.storage import Store

from custom_components.german_electricity_prices.price_models import ScheduleStatus
from custom_components.german_electricity_prices.price_source import (
    DataSource,
    PriceCommunicationError,
    PriceRateLimitError,
)

from .conftest import (
    START,
    TODAY,
    TOKEN,
    TOMORROW,
    FakeUpstream,
    advance,
    day_schedule,
    setup_entry,
    wait_until_loaded,
)

if TYPE_CHECKING:
    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

PRICE = "sensor.german_electricity_prices_current_price"
STATUS = "sensor.german_electricity_prices_entso_e_refresh_status"
LAST_REFRESH = "sensor.german_electricity_prices_entso_e_last_successful_refresh"


def price(hass: HomeAssistant) -> float | None:
    """Return the current price, or None when absent or unavailable."""
    state = hass.states.get(PRICE)
    if state is None or state.state == STATE_UNAVAILABLE:
        return None
    return float(state.state)


def cache_key(entry: MockConfigEntry) -> str:
    """Return the storage key owned by the entry's ENTSO-E data source."""
    return f"german_electricity_prices.{entry.entry_id}.entsoe"


def stored_schedules(
    hass_storage: dict[str, Any], entry: MockConfigEntry
) -> dict[str, Any]:
    """Return stored schedules by delivery date."""
    data = hass_storage[cache_key(entry)]["data"]
    return {item["delivery_date"]: item for item in data["schedules"]}


async def test_setup_shows_price_and_healthy_refresh(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """A first successful fetch is current, ok and recorded as the last success."""
    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    assert upstream.calls == [TODAY, TOMORROW]
    assert price(hass) == 0.10
    status = hass.states.get(STATUS)
    assert status.state == "ok"
    assert status.attributes["error_category"] is None
    assert hass.states.get(LAST_REFRESH).state == START.isoformat()


async def test_setup_creates_the_entsoe_coordinator_and_attribution(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Only ENTSO-E is configured today, and its entities credit it."""
    await setup_entry(hass, entry)

    coordinators = entry.runtime_data.coordinators
    assert [coordinator.data_source for coordinator in coordinators] == [
        DataSource.ENTSOE
    ]
    assert entry.runtime_data.coordinator is coordinators[0]
    attribution = hass.states.get(PRICE).attributes["attribution"]
    assert attribution == "Data: ENTSO-E Transparency Platform"


async def test_saved_cache_is_bounded_and_holds_no_secret(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Only the current and next delivery day are stored, with no token."""
    await setup_entry(hass, entry)

    stored = hass_storage[cache_key(entry)]
    assert stored["version"] == 1
    assert sorted(stored_schedules(hass_storage, entry)) == [
        TODAY.isoformat(),
        TOMORROW.isoformat(),
    ]
    assert TOKEN not in json.dumps(stored)


async def test_offline_restart_serves_saved_tomorrow_as_today(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Yesterday's saved tomorrow is today's price offline, until coverage ends."""
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, "0.30")
    await setup_entry(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)

    clock.tick(timedelta(days=1))
    upstream.fail_all(PriceCommunicationError("offline"))
    upstream.calls.clear()
    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    assert price(hass) == 0.30
    status = hass.states.get(STATUS)
    assert status.state == "error"
    assert status.attributes["error_category"] == "communication"
    assert hass.states.get(LAST_REFRESH).state == START.isoformat()

    await advance(hass, clock, timedelta(hours=14))
    assert price(hass) is None


async def test_restored_cache_is_not_a_successful_refresh(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """During the restart's first failed refresh the restored time is kept."""
    await setup_entry(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)

    clock.tick(timedelta(hours=3))
    upstream.fail_all(PriceRateLimitError(600))
    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    assert hass.states.get(LAST_REFRESH).state == START.isoformat()
    assert hass.states.get(STATUS).state == "error"


def _wrong_zone(data: dict[str, Any]) -> None:
    data["schedules"][0]["zone"] = "10YOTHER-------1"


def _bad_unit(data: dict[str, Any]) -> None:
    data["schedules"][0]["unit"] = "MWh"


def _wrong_currency(data: dict[str, Any]) -> None:
    data["schedules"][0]["currency"] = "USD"


def _overlapping(data: dict[str, Any]) -> None:
    intervals = data["schedules"][0]["intervals"]
    intervals[1][0] = intervals[0][0]


def _non_numeric_price(data: dict[str, Any]) -> None:
    data["schedules"][0]["intervals"][0][2] = "free"


def _missing_field(data: dict[str, Any]) -> None:
    del data["schedules"][0]["status"]


def _status_mismatch(data: dict[str, Any]) -> None:
    data["schedules"][0]["intervals"].pop()


def _not_a_dict(data: dict[str, Any]) -> None:
    data["schedules"] = "garbage"


INVALID_CACHES = [
    _wrong_zone,
    _bad_unit,
    _wrong_currency,
    _overlapping,
    _non_numeric_price,
    _missing_field,
    _status_mismatch,
    _not_a_dict,
]


async def _saved_valid_cache(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    hass_storage: dict[str, Any],
) -> dict[str, Any]:
    await setup_entry(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    return hass_storage[cache_key(entry)]["data"]


@pytest.mark.parametrize("corrupt", INVALID_CACHES)
async def test_invalid_cache_never_yields_a_price_and_upstream_recovers(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    corrupt: Any,
) -> None:
    """An untrusted cache is ignored, reported safely and replaced after a fetch."""
    data = await _saved_valid_cache(hass, entry, hass_storage)
    corrupt(data)

    upstream.fail_all(PriceCommunicationError("offline"))
    assert await setup_entry(hass, entry) is ConfigEntryState.SETUP_RETRY
    assert price(hass) is None

    upstream.default = None
    upstream.responses[TODAY] = day_schedule(TODAY, "0.20")
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, "0.20")
    clock.tick(timedelta(hours=1))
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert price(hass) == 0.20
    assert hass.states.get(STATUS).attributes["error_category"] is None
    assert "Ignoring invalid cached prices" in caplog.text
    assert TOKEN not in caplog.text
    first_interval = stored_schedules(hass_storage, entry)[TODAY.isoformat()][
        "intervals"
    ][0]
    assert first_interval[2] == "0.20"


async def test_unsupported_storage_version_is_ignored(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """A cache written by a newer version cannot yield prices."""
    hass_storage[cache_key(entry)] = {
        "version": 99,
        "minor_version": 1,
        "key": cache_key(entry),
        "data": {"schedules": [], "last_successful_refresh": None},
    }

    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED
    assert hass.states.get(STATUS).state == "ok"
    assert price(hass) == 0.10


async def test_expired_cache_is_discarded(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """A cache whose delivery days have passed gives no price when offline."""
    await setup_entry(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)

    clock.tick(timedelta(days=3))
    upstream.fail_all(PriceCommunicationError("offline"))
    assert await setup_entry(hass, entry) is ConfigEntryState.SETUP_RETRY
    assert price(hass) is None


async def test_stored_auction_option_is_ignored(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """An auction option from an earlier version neither empties nor changes prices."""
    await setup_entry(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)

    hass.config_entries.async_update_entry(entry, options={"auction": "exaa"})
    clock.tick(timedelta(hours=3))
    upstream.fail_all(PriceCommunicationError("offline"))
    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    assert price(hass) == 0.10


async def test_invalid_stored_surcharges_fail_setup_without_contacting_entsoe(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """Corrupt surcharge options never yield a wrong price or a request."""
    hass.config_entries.async_update_entry(
        entry, options={"surcharges": [{"name": "", "kind": "fixed", "value": "0.1"}]}
    )

    assert await setup_entry(hass, entry) is ConfigEntryState.SETUP_ERROR

    assert hass.states.get(PRICE) is None
    assert upstream.calls == []


async def test_failed_write_is_reported_and_not_claimed_saved(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A swallowed write error is still reported as a storage problem."""
    with patch.object(Store, "async_save"):
        await setup_entry(hass, entry)

    assert cache_key(entry) not in hass_storage
    status = hass.states.get(STATUS)
    assert status.state == "ok"
    assert status.attributes["error_category"] == "storage"
    assert price(hass) == 0.10
    assert "Unable to persist the price cache" in caplog.text


async def test_ordinary_unload_keeps_cache_and_cancels_refreshes(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Unload keeps usable storage and leaves no pending refresh behind."""
    await setup_entry(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)

    assert cache_key(entry) in hass_storage
    upstream.calls.clear()
    await advance(hass, clock, timedelta(hours=2))
    assert upstream.calls == []


async def test_removal_deletes_only_its_own_cache(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Removing the entry deletes its cache and stops refreshing."""
    other = "german_electricity_prices.other"
    hass_storage[other] = {"version": 1, "key": other}
    await setup_entry(hass, entry)

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()

    assert cache_key(entry) not in hass_storage
    assert other in hass_storage
    upstream.calls.clear()
    await advance(hass, clock, timedelta(hours=2))
    assert upstream.calls == []


async def test_setup_without_coverage_retries_and_honors_rate_limit(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """No cache and no prices: setup retries, but not before the rate limit ends."""
    upstream.fail_all(PriceRateLimitError(1200))

    assert await setup_entry(hass, entry) is ConfigEntryState.SETUP_RETRY
    assert upstream.calls == [TODAY]
    assert price(hass) is None

    await advance(hass, clock, timedelta(minutes=15))
    assert upstream.calls == [TODAY]

    upstream.responses[TODAY] = day_schedule(TODAY)
    await advance(hass, clock, timedelta(minutes=6))
    await wait_until_loaded(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert price(hass) == 0.10


async def test_reload_during_backoff_keeps_retrying_after_coverage_ends(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """A setup deferred by backoff still retries if its later refresh fails."""
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.NO_DATA)
    await setup_entry(hass, entry)

    clock.tick(timedelta(hours=10, minutes=15))
    upstream.fail_all(PriceRateLimitError(1200))
    await entry.runtime_data.coordinator.async_refresh()
    await hass.config_entries.async_unload(entry.entry_id)

    upstream.calls.clear()
    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED
    assert upstream.calls == []
    assert price(hass) == 0.10

    await advance(hass, clock, timedelta(minutes=20))
    assert upstream.calls == [TOMORROW]
    assert price(hass) is None

    upstream.default = None
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, "0.30")
    await advance(hass, clock, timedelta(minutes=21))
    assert hass.states.get(STATUS).state == "ok"
    assert price(hass) == 0.30


async def test_valid_no_data_is_a_publication_outcome_not_a_failure(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """No data for either day sets up cleanly with an unavailable price."""
    upstream.responses[TODAY] = day_schedule(TODAY, status=ScheduleStatus.NO_DATA)
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.NO_DATA)

    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED
    assert hass.states.get(STATUS).state == "ok"
    assert price(hass) is None


async def test_a_scheduled_value_added_to_stored_options_applies_after_reload(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """
    A new scheduled value reprices the cached intervals after a reload.

    The options flow reloads the entry whenever the stored options differ, which
    includes a change of scheduled values only.
    """
    fee = {"name": "Fee", "kind": "fixed", "value": "0.07"}
    hass.config_entries.async_update_entry(entry, options={"surcharges": [fee]})
    await setup_entry(hass, entry)
    assert price(hass) == 0.17
    upstream.calls.clear()

    scheduled = {**fee, "schedule": [{"effective_date": "2026-12-07", "value": "0.02"}]}
    hass.config_entries.async_update_entry(entry, options={"surcharges": [scheduled]})
    await hass.config_entries.async_reload(entry.entry_id)
    await wait_until_loaded(hass, entry)

    assert price(hass) == 0.12
    assert upstream.calls == []
