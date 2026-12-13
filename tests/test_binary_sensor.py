"""Verify tomorrow-data availability through Home Assistant."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.helpers import entity_registry as er

from custom_components.european_electricity_prices.price_client import (
    EntsoeCommunicationError,
)
from custom_components.european_electricity_prices.price_models import ScheduleStatus

from .conftest import (
    TOMORROW,
    FakeUpstream,
    advance,
    day_schedule,
    setup_entry,
)
from .test_lifecycle import STATUS

if TYPE_CHECKING:
    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

AVAILABLE = "binary_sensor.european_electricity_prices_tomorrow_data_available"


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (ScheduleStatus.COMPLETE, "on"),
        (ScheduleStatus.PARTIAL, "off"),
        (ScheduleStatus.NO_DATA, "off"),
    ],
)
async def test_availability_requires_a_complete_next_day(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    status: ScheduleStatus,
    expected: str,
) -> None:
    """Missing or partial publication is off, and a valid refresh stays healthy."""
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=status)
    await setup_entry(hass, entry)

    assert hass.states.get(AVAILABLE).state == expected
    assert hass.states.get(STATUS).state == "ok"


async def test_cached_availability_survives_a_failed_refresh_visibly(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """The cached indication stays on while refresh health reports the failure."""
    await setup_entry(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    upstream.fail_all(EntsoeCommunicationError("offline"))

    clock.tick(timedelta(hours=1))
    await setup_entry(hass, entry)

    assert hass.states.get(AVAILABLE).state == "on"
    assert hass.states.get(STATUS).state == "error"


async def test_availability_refers_to_the_new_tomorrow_at_berlin_midnight(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """The cached day turns into today locally, leaving no tomorrow and no request."""
    await hass.config.async_set_time_zone("Pacific/Auckland")
    clock.move_to(datetime(2026, 12, 7, 22, 30, tzinfo=UTC))
    await setup_entry(hass, entry)
    assert hass.states.get(AVAILABLE).state == "on"

    upstream.calls.clear()
    await advance(hass, clock, timedelta(minutes=29))
    assert hass.states.get(AVAILABLE).state == "on"
    await advance(hass, clock, timedelta(minutes=1))

    assert hass.states.get(AVAILABLE).state == "off"
    assert hass.states.get(STATUS).state == "ok"
    assert upstream.calls == []


async def test_availability_has_stable_identity_and_unloads_cleanly(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Identity includes the market, and unload leaves no timer that fetches."""
    await setup_entry(hass, entry)
    registry = er.async_get(hass)
    assert (
        registry.async_get(AVAILABLE).unique_id
        == f"{entry.entry_id}-{entry.unique_id}-tomorrow_data_available"
    )

    assert await hass.config_entries.async_unload(entry.entry_id)
    upstream.calls.clear()
    await advance(hass, clock, timedelta(hours=14))

    assert upstream.calls == []
