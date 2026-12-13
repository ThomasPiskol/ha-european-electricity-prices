"""Verify refresh cadence, backoff and health through Home Assistant."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING, Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.util import dt as dt_util

from custom_components.european_electricity_prices.const import CONF_AUCTION
from custom_components.european_electricity_prices.price_client import (
    EntsoeAmbiguousDataError,
    EntsoeAuthenticationError,
    EntsoeCommunicationError,
    EntsoeInvalidDocumentError,
    EntsoeRateLimitError,
    EntsoeRequestError,
    EntsoeServerError,
)
from custom_components.european_electricity_prices.price_models import (
    Auction,
    ScheduleStatus,
)
from custom_components.european_electricity_prices.refresh import (
    backoff_delay,
    next_refresh,
)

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
DAY_AFTER = date(2026, 12, 9)
JITTER = "custom_components.european_electricity_prices.refresh.random.uniform"
HANDLER = "european_electricity_prices"
NO_JITTER = patch(JITTER, return_value=0)


def health(hass: HomeAssistant) -> tuple[str, Any]:
    """Return refresh status and error category."""
    state = hass.states.get(STATUS)
    return state.state, state.attributes["error_category"]


async def setup_awaiting_tomorrow(
    hass: HomeAssistant, entry: MockConfigEntry, upstream: FakeUpstream
) -> None:
    """Set up after publication with tomorrow unpublished, so it is polled."""
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.NO_DATA)
    await setup_entry(hass, entry)
    upstream.calls.clear()


async def test_complete_days_wait_for_the_next_publication_across_midnight(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Complete days are final: the next request is the new tomorrow at 13:00."""
    with NO_JITTER:
        await setup_entry(hass, entry)
        upstream.calls.clear()

        # START is 13:30 Berlin; the next SDAC publication is 13:00 tomorrow.
        await advance(hass, clock, timedelta(hours=23, minutes=29))
        assert upstream.calls == []
        await advance(hass, clock, MINUTE)
    assert upstream.calls == [DAY_AFTER]


@pytest.mark.parametrize(
    ("auction", "publication"),
    [
        (Auction.SDAC, datetime(2026, 12, 7, 12, tzinfo=UTC)),
        (Auction.EXAA, datetime(2026, 12, 7, 10, 15, tzinfo=UTC)),
    ],
)
async def test_missing_tomorrow_is_not_requested_before_publication(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
    auction: Auction,
    publication: datetime,
) -> None:
    """Each auction's tomorrow is requested from one hour after its gate closure."""
    hass.config_entries.async_update_entry(entry, options={CONF_AUCTION: auction})
    clock.move_to(datetime(2026, 12, 7, 7, tzinfo=UTC))
    with NO_JITTER:
        await setup_entry(hass, entry)
        assert upstream.calls == [TODAY]
        assert hass.states.get(STATUS).state == "ok"
        upstream.calls.clear()

        await advance(hass, clock, publication - MINUTE - dt_util.utcnow())
        assert upstream.calls == []
        await advance(hass, clock, MINUTE)
    assert upstream.calls == [TOMORROW]


async def test_publication_waits_are_jittered_by_at_most_five_minutes() -> None:
    """Installations spread their first request after publication."""
    now = datetime(2026, 12, 7, 7, tzinfo=UTC)
    schedules = {TODAY: day_schedule(TODAY)}
    publication = datetime(2026, 12, 7, 12, tzinfo=UTC)
    for _ in range(50):
        when = next_refresh(schedules, now, Auction.SDAC)
        assert publication <= when <= publication + 5 * MINUTE


async def test_absent_tomorrow_is_polled_every_fifteen_minutes_until_complete(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """After publication only the missing day is polled, and polling then stops."""
    await setup_awaiting_tomorrow(hass, entry, upstream)
    assert health(hass) == ("ok", None)

    await advance(hass, clock, 14 * MINUTE)
    assert upstream.calls == []
    await advance(hass, clock, MINUTE)
    assert upstream.calls == [TOMORROW]

    upstream.responses[TOMORROW] = day_schedule(TOMORROW)
    await advance(hass, clock, 15 * MINUTE)
    upstream.calls.clear()
    await advance(hass, clock, timedelta(hours=12))
    assert upstream.calls == []


async def test_partial_tomorrow_is_polled_every_fifteen_minutes(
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
    assert upstream.calls == [TOMORROW]


async def test_incomplete_today_is_polled_every_fifteen_minutes_before_publication(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """A partial today is polled at any hour, without asking for tomorrow early."""
    clock.move_to(datetime(2026, 12, 7, 7, tzinfo=UTC))
    upstream.responses[TODAY] = day_schedule(TODAY, status=ScheduleStatus.PARTIAL)
    await setup_entry(hass, entry)
    upstream.calls.clear()

    await advance(hass, clock, 15 * MINUTE)
    assert upstream.calls == [TODAY]


async def test_transient_failures_back_off_exponentially_and_recover(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Delays double from one minute up to one hour and reset after a success."""
    await setup_awaiting_tomorrow(hass, entry, upstream)
    upstream.fail_all(EntsoeServerError("down"))

    with patch(JITTER, return_value=0):
        await advance(hass, clock, 15 * MINUTE)
        for expected in (1, 2, 4, 8, 16, 32, 60, 60):
            upstream.calls.clear()
            await advance(hass, clock, expected * MINUTE - timedelta(seconds=1))
            assert upstream.calls == [], expected
            await advance(hass, clock, timedelta(seconds=1))
            assert upstream.calls, expected

    assert health(hass) == ("error", "server")
    assert price(hass) == 0.10

    upstream.default = None
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, "0.22")
    upstream.calls.clear()
    await advance(hass, clock, 60 * MINUTE)
    assert health(hass) == ("ok", None)
    assert upstream.calls == [TOMORROW]


async def test_backoff_jitter_stays_bounded() -> None:
    """Delays never drop below the base nor exceed the one-hour cap."""
    for failures in (1, 2, 3, 7, 50, 10_000):
        for _ in range(50):
            delay = backoff_delay(failures)
            base = min(
                timedelta(minutes=2 ** (min(failures, 7) - 1)), timedelta(hours=1)
            )
            assert base <= delay <= timedelta(hours=1)


async def test_failed_refresh_keeps_covered_price_and_later_success_restores_health(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Known prices stay usable during a failure; recovery clears health."""
    await setup_awaiting_tomorrow(hass, entry, upstream)
    upstream.fail_all(EntsoeCommunicationError("offline"))
    await advance(hass, clock, 15 * MINUTE)

    assert price(hass) == 0.10
    assert health(hass) == ("error", "communication")
    assert hass.states.get(LAST_REFRESH).state == START.isoformat()

    upstream.default = None
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, "0.50")
    await advance(hass, clock, 10 * MINUTE)
    assert health(hass) == ("ok", None)
    assert hass.states.get(LAST_REFRESH).state != START.isoformat()


async def test_rate_limit_blocks_every_request_until_the_advised_time(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """A 20-minute advice stops scheduled and manual refreshes until it elapses."""
    await setup_awaiting_tomorrow(hass, entry, upstream)
    upstream.responses[TOMORROW] = EntsoeRateLimitError(1200)
    await advance(hass, clock, 15 * MINUTE)
    assert upstream.calls == [TOMORROW]
    assert health(hass) == ("error", "rate_limit")
    upstream.calls.clear()

    await advance(hass, clock, 19 * MINUTE)
    await entry.runtime_data.coordinator.async_request_refresh()
    await hass.async_block_till_done()
    assert upstream.calls == []

    upstream.responses[TOMORROW] = day_schedule(TOMORROW)
    await advance(hass, clock, MINUTE)
    assert upstream.calls == [TOMORROW]
    assert health(hass) == ("ok", None)


async def test_today_failure_does_not_discard_tomorrow_and_stops_after_rate_limit(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """A rate-limited day ends the reload refresh without requesting the other."""
    await setup_entry(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    upstream.responses[TODAY] = EntsoeRateLimitError(600)
    upstream.calls.clear()

    clock.tick(timedelta(hours=1))
    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    assert upstream.calls == [TODAY]
    assert price(hass) == 0.10
    tomorrow = hass.states.get(
        "binary_sensor.european_electricity_prices_tomorrow_data_available"
    )
    assert tomorrow.state == "on"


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
    await hass.config_entries.async_unload(entry.entry_id)
    upstream.responses[TODAY] = day_schedule(TODAY, "0.15")
    upstream.responses[TOMORROW] = EntsoeAmbiguousDataError("conflict")
    upstream.calls.clear()

    clock.tick(timedelta(hours=1))
    await setup_entry(hass, entry)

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
    assert upstream.calls == [TOMORROW]


async def test_reload_retries_only_failed_today(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """A verified tomorrow stays final while cached today needs verification."""
    await setup_entry(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    upstream.responses[TODAY] = EntsoeInvalidDocumentError("bad")
    await setup_entry(hass, entry)
    assert health(hass) == ("error", "invalid_data")
    upstream.calls.clear()
    upstream.responses[TODAY] = day_schedule(TODAY, "0.25")
    await advance(hass, clock, 60 * MINUTE)
    assert upstream.calls == [TODAY]
    assert price(hass) == 0.25
    assert health(hass) == ("ok", None)


async def test_invalid_and_rejected_data_retry_hourly_without_backoff(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Unusable responses retry hourly until a fetch really succeeds."""
    await setup_awaiting_tomorrow(hass, entry, upstream)
    delay = 15 * MINUTE
    for error, category in (
        (EntsoeInvalidDocumentError("bad"), "invalid_data"),
        (EntsoeRequestError("no"), "request_rejected"),
    ):
        upstream.responses[TOMORROW] = error
        await advance(hass, clock, delay)
        assert health(hass) == ("error", category)
        upstream.calls.clear()
        await advance(hass, clock, 59 * MINUTE)
        assert upstream.calls == []
        await advance(hass, clock, MINUTE)
        assert upstream.calls
        assert health(hass) == ("error", category)
        delay = 60 * MINUTE

    upstream.responses[TOMORROW] = day_schedule(TOMORROW)
    await advance(hass, clock, 60 * MINUTE)
    assert health(hass) == ("ok", None)


async def test_authentication_failure_starts_reauth_and_stops_requests(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Known prices stay valid, one reauth flow starts and requests stop."""
    await setup_awaiting_tomorrow(hass, entry, upstream)
    upstream.responses[TOMORROW] = EntsoeAuthenticationError("denied")

    await advance(hass, clock, 15 * MINUTE)

    assert upstream.calls == [TOMORROW]
    assert health(hass) == ("error", "authentication")
    assert price(hass) == 0.10
    flows = hass.config_entries.flow.async_progress_by_handler(HANDLER)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]

    await advance(hass, clock, timedelta(hours=5))
    await entry.runtime_data.coordinator.async_request_refresh()
    await hass.async_block_till_done()
    assert upstream.calls == [TOMORROW]
    assert len(hass.config_entries.flow.async_progress_by_handler(HANDLER)) == 1


async def test_authentication_failure_without_coverage_fails_setup_into_reauth(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """With nothing known, a rejected token ends setup and asks for a new one."""
    upstream.fail_all(EntsoeAuthenticationError("denied"))

    assert await setup_entry(hass, entry) is ConfigEntryState.SETUP_ERROR
    assert upstream.calls == [TODAY]
    flows = hass.config_entries.flow.async_progress_by_handler(HANDLER)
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
    # Partial coverage ends at 13:00 UTC (14:00 Berlin).
    await advance(hass, clock, 31 * MINUTE)
    assert hass.states.get(PRICE).state == STATE_UNAVAILABLE

    upstream.default = None
    upstream.responses[TODAY] = day_schedule(TODAY, "0.40")
    await advance(hass, clock, 10 * MINUTE)
    assert price(hass) == 0.40

    await advance(hass, clock, 24 * 60 * MINUTE)
    assert price(hass) is not None
