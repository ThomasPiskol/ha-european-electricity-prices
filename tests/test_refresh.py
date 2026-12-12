"""Verify refresh cadence, backoff and health through Home Assistant."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE

from custom_components.grid_price.price_client import (
    EntsoeAmbiguousDataError,
    EntsoeAuthenticationError,
    EntsoeCommunicationError,
    EntsoeInvalidDocumentError,
    EntsoeRateLimitError,
    EntsoeRequestError,
    EntsoeServerError,
)
from custom_components.grid_price.price_models import ScheduleStatus
from custom_components.grid_price.refresh import backoff_delay

from .conftest import (
    START,
    TODAY,
    TOMORROW,
    FakeUpstream,
    advance,
    day_schedule,
    setup_entry,
)
from .test_lifecycle import LAST_REFRESH, PRICE, STATUS, price, stored_schedules

if TYPE_CHECKING:
    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

MINUTE = timedelta(minutes=1)


def health(hass: HomeAssistant) -> tuple[str, Any]:
    """Return refresh status and error category."""
    state = hass.states.get(STATUS)
    return state.state, state.attributes["error_category"]


async def test_complete_tomorrow_is_refreshed_hourly(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """With tomorrow complete the normal schedule is one refresh per hour."""
    await setup_entry(hass, entry)
    upstream.calls.clear()

    await advance(hass, clock, 59 * MINUTE)
    assert upstream.calls == []
    await advance(hass, clock, MINUTE)
    assert upstream.calls == [TODAY, TOMORROW]


async def test_absent_tomorrow_is_retried_every_fifteen_minutes(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Missing publication is retried quickly and then settles to hourly."""
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.NO_DATA)
    await setup_entry(hass, entry)
    assert health(hass) == ("ok", None)
    upstream.calls.clear()

    await advance(hass, clock, 14 * MINUTE)
    assert upstream.calls == []
    await advance(hass, clock, MINUTE)
    assert upstream.calls == [TODAY, TOMORROW]

    upstream.responses[TOMORROW] = day_schedule(TOMORROW)
    await advance(hass, clock, 15 * MINUTE)
    upstream.calls.clear()
    await advance(hass, clock, 15 * MINUTE)
    assert upstream.calls == []
    await advance(hass, clock, 45 * MINUTE)
    assert upstream.calls == [TODAY, TOMORROW]


async def test_partial_tomorrow_is_retried_every_fifteen_minutes(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Partial publication uses the same quick cadence as absent publication."""
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.PARTIAL)
    await setup_entry(hass, entry)
    upstream.calls.clear()

    await advance(hass, clock, 15 * MINUTE)
    assert upstream.calls == [TODAY, TOMORROW]


async def test_refresh_runs_at_local_midnight_offline_prices_roll_over(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """The new tomorrow is requested at midnight; saved intervals roll over offline."""
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, "0.30")
    await setup_entry(hass, entry)
    assert price(hass) == 0.10

    upstream.fail_all(EntsoeCommunicationError("offline"))
    upstream.calls.clear()
    await advance(hass, clock, timedelta(hours=13))

    assert price(hass) == 0.30
    assert upstream.calls
    assert health(hass) == ("error", "communication")


async def test_transient_failures_back_off_exponentially_and_recover(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Delays double from one minute up to one hour and reset after a success."""
    await setup_entry(hass, entry)
    upstream.fail_all(EntsoeServerError("down"))

    with patch("custom_components.grid_price.refresh.random.uniform", return_value=0):
        await advance(hass, clock, 60 * MINUTE)
        for expected in (1, 2, 4, 8, 16, 32, 60, 60):
            upstream.calls.clear()
            await advance(hass, clock, expected * MINUTE - timedelta(seconds=1))
            assert upstream.calls == [], expected
            await advance(hass, clock, timedelta(seconds=1))
            assert upstream.calls, expected

    assert health(hass) == ("error", "server")
    assert price(hass) == 0.10

    upstream.default = None
    upstream.responses[TODAY] = day_schedule(TODAY, "0.22")
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, "0.22")
    await advance(hass, clock, 60 * MINUTE)
    assert health(hass) == ("ok", None)
    assert price(hass) == 0.22


async def test_backoff_jitter_stays_bounded() -> None:
    """Delays never drop below the base nor exceed the one-hour cap."""
    for failures in (1, 2, 3, 7, 50, 10_000):
        for _ in range(50):
            delay = backoff_delay(failures)
            base = min(
                timedelta(minutes=2 ** (min(failures, 7) - 1)), timedelta(hours=1)
            )
            assert base <= delay <= timedelta(hours=1)


async def test_failed_refresh_keeps_covered_price_and_later_success_corrects_it(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Known prices stay usable during a failure; recovery updates and clears health."""
    await setup_entry(hass, entry)
    upstream.fail_all(EntsoeCommunicationError("offline"))
    await advance(hass, clock, 60 * MINUTE)

    assert price(hass) == 0.10
    assert health(hass) == ("error", "communication")
    assert hass.states.get(LAST_REFRESH).state == START.isoformat()

    upstream.default = None
    upstream.responses[TODAY] = day_schedule(TODAY, "0.50")
    await advance(hass, clock, 10 * MINUTE)
    assert price(hass) == 0.50
    assert health(hass) == ("ok", None)
    assert hass.states.get(LAST_REFRESH).state != START.isoformat()


async def test_rate_limit_blocks_every_request_until_the_advised_time(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """A 20-minute advice stops scheduled and manual refreshes until it elapses."""
    await setup_entry(hass, entry)
    upstream.responses[TODAY] = EntsoeRateLimitError(1200)
    await advance(hass, clock, 60 * MINUTE)
    assert upstream.calls[-1] == TODAY
    assert health(hass) == ("error", "rate_limit")
    upstream.calls.clear()

    await advance(hass, clock, 19 * MINUTE)
    await entry.runtime_data.coordinator.async_request_refresh()
    await hass.async_block_till_done()
    assert upstream.calls == []

    upstream.responses[TODAY] = day_schedule(TODAY)
    await advance(hass, clock, MINUTE)
    assert upstream.calls == [TODAY, TOMORROW]
    assert health(hass) == ("ok", None)


async def test_today_failure_does_not_discard_tomorrow_and_stops_after_rate_limit(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """A rate-limited day ends the refresh without requesting the other day."""
    await setup_entry(hass, entry)
    upstream.responses[TODAY] = EntsoeRateLimitError(600)
    upstream.calls.clear()

    await advance(hass, clock, 60 * MINUTE)

    assert upstream.calls == [TODAY]


async def test_ambiguous_tomorrow_keeps_todays_update_and_cached_tomorrow(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Each day is isolated: today updates and is stored, tomorrow stays cached."""
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, "0.30")
    await setup_entry(hass, entry)
    upstream.responses[TODAY] = day_schedule(TODAY, "0.15")
    upstream.responses[TOMORROW] = EntsoeAmbiguousDataError("conflict")
    upstream.calls.clear()

    await advance(hass, clock, 60 * MINUTE)

    assert price(hass) == 0.15
    assert health(hass) == ("error", "ambiguous_data")
    assert hass.states.get(LAST_REFRESH).state == START.isoformat()
    saved = stored_schedules(hass_storage, entry)
    assert saved[TODAY.isoformat()]["intervals"][0][2] == "0.15"
    assert saved[TOMORROW.isoformat()]["intervals"][0][2] == "0.30"

    upstream.calls.clear()
    await advance(hass, clock, 59 * MINUTE)
    assert upstream.calls == []
    await advance(hass, clock, MINUTE)
    assert upstream.calls == [TODAY, TOMORROW]


async def test_invalid_and_rejected_data_retry_hourly_without_backoff(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Unusable responses use the normal schedule until a fetch really succeeds."""
    await setup_entry(hass, entry)
    for error, category in (
        (EntsoeInvalidDocumentError("bad"), "invalid_data"),
        (EntsoeRequestError("no"), "request_rejected"),
    ):
        upstream.responses[TODAY] = error
        await advance(hass, clock, 60 * MINUTE)
        assert health(hass) == ("error", category)
        upstream.calls.clear()
        await advance(hass, clock, 59 * MINUTE)
        assert upstream.calls == []
        await advance(hass, clock, MINUTE)
        assert upstream.calls
        assert health(hass) == ("error", category)

    upstream.responses[TODAY] = day_schedule(TODAY)
    await advance(hass, clock, 60 * MINUTE)
    assert health(hass) == ("ok", None)


async def test_authentication_failure_starts_reauth_and_stops_requests(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Known prices stay valid, one reauth flow starts and requests stop."""
    await setup_entry(hass, entry)
    upstream.responses[TODAY] = EntsoeAuthenticationError("denied")
    upstream.calls.clear()

    await advance(hass, clock, 60 * MINUTE)

    assert upstream.calls == [TODAY]
    assert health(hass) == ("error", "authentication")
    assert price(hass) == 0.10
    flows = hass.config_entries.flow.async_progress_by_handler("grid_price")
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]

    await advance(hass, clock, timedelta(hours=5))
    await entry.runtime_data.coordinator.async_request_refresh()
    await hass.async_block_till_done()
    assert upstream.calls == [TODAY]
    assert len(hass.config_entries.flow.async_progress_by_handler("grid_price")) == 1


async def test_authentication_failure_without_coverage_fails_setup_into_reauth(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """With nothing known, a rejected token ends setup and asks for a new one."""
    upstream.fail_all(EntsoeAuthenticationError("denied"))

    assert await setup_entry(hass, entry) is ConfigEntryState.SETUP_ERROR
    assert upstream.calls == [TODAY]
    flows = hass.config_entries.flow.async_progress_by_handler("grid_price")
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_price_lapses_without_fetch_and_returns_when_coverage_arrives(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Coverage ends offline, and a later refresh brings the price back."""
    upstream.responses[TODAY] = day_schedule(TODAY, status=ScheduleStatus.PARTIAL)
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.NO_DATA)
    await setup_entry(hass, entry)
    assert price(hass) == 0.10

    upstream.fail_all(EntsoeCommunicationError("offline"))
    # Partial coverage ends at 11:00 UTC (12:00 Berlin).
    await advance(hass, clock, 61 * MINUTE)
    assert hass.states.get(PRICE).state == STATE_UNAVAILABLE

    upstream.default = None
    upstream.responses[TODAY] = day_schedule(TODAY, "0.40")
    await advance(hass, clock, 10 * MINUTE)
    assert price(hass) == 0.40

    await advance(hass, clock, 24 * 60 * MINUTE)
    assert price(hass) is not None
