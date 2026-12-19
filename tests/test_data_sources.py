"""Verify that each data source refreshes, caches and fails independently."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from homeassistant.config_entries import SOURCE_REAUTH

from custom_components.german_electricity_prices.const import DOMAIN
from custom_components.german_electricity_prices.coordinator import (
    ElectricityPricesDataUpdateCoordinator,
)
from custom_components.german_electricity_prices.data import entry_retry_state
from custom_components.german_electricity_prices.price_cache import PriceCache
from custom_components.german_electricity_prices.price_models import ScheduleStatus
from custom_components.german_electricity_prices.price_source import (
    DataSource,
    PriceAuthenticationError,
    PriceRateLimitError,
)

from .conftest import (
    TODAY,
    TOMORROW,
    FakeUpstream,
    day_schedule,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable

    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.german_electricity_prices.price_source import PriceSource

pytestmark = pytest.mark.usefixtures("clock")


@pytest.fixture
async def coordinator_for(
    hass: HomeAssistant, entry: MockConfigEntry
) -> AsyncGenerator[Callable[[PriceSource], ElectricityPricesDataUpdateCoordinator]]:
    """Build the coordinator of a scripted source, as setup does."""
    created: list[ElectricityPricesDataUpdateCoordinator] = []

    def build(source: PriceSource) -> ElectricityPricesDataUpdateCoordinator:
        coordinator = ElectricityPricesDataUpdateCoordinator(
            hass,
            entry,
            source,
            PriceCache(hass, entry.entry_id, source.data_source),
            entry_retry_state(hass, entry, source.data_source),
        )
        created.append(coordinator)
        return coordinator

    yield build
    for coordinator in created:
        await coordinator.async_shutdown()


def storage_key(entry: MockConfigEntry, source: DataSource) -> str:
    """Return the key under which the entry stores one source's prices."""
    return f"{DOMAIN}.{entry.entry_id}.{source.value}"


async def test_each_source_keeps_its_own_prices_and_cache(
    hass_storage: dict[str, Any],
    entry: MockConfigEntry,
    coordinator_for: Callable[[PriceSource], ElectricityPricesDataUpdateCoordinator],
) -> None:
    """Two sources of one entry never share known prices or a stored cache."""
    entsoe = FakeUpstream(DataSource.ENTSOE)
    smard = FakeUpstream(DataSource.SMARD)
    smard.responses[TODAY] = day_schedule(TODAY, "0.20")
    smard.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.NO_DATA)
    entsoe_coordinator = coordinator_for(entsoe)
    smard_coordinator = coordinator_for(smard)

    await entsoe_coordinator.async_refresh()
    await smard_coordinator.async_refresh()

    assert str(entsoe_coordinator.data[0].intervals[0].price) == "0.10"
    assert str(smard_coordinator.data[0].intervals[0].price) == "0.20"
    entsoe_stored = hass_storage[storage_key(entry, DataSource.ENTSOE)]["data"]
    smard_stored = hass_storage[storage_key(entry, DataSource.SMARD)]["data"]
    assert [item["status"] for item in entsoe_stored["schedules"]] == [
        "complete",
        "complete",
    ]
    assert [item["status"] for item in smard_stored["schedules"]] == [
        "complete",
        "no_data",
    ]
    assert entsoe_stored["schedules"][0]["intervals"][0][2] == "0.10"
    assert smard_stored["schedules"][0]["intervals"][0][2] == "0.20"


async def test_a_rate_limited_source_does_not_delay_another(
    coordinator_for: Callable[[PriceSource], ElectricityPricesDataUpdateCoordinator],
) -> None:
    """Retry-After backs off its own source only; another keeps polling."""
    entsoe = FakeUpstream(DataSource.ENTSOE)
    entsoe.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.NO_DATA)
    smard = FakeUpstream(DataSource.SMARD)
    smard.fail_all(PriceRateLimitError(1200))
    entsoe_coordinator = coordinator_for(entsoe)
    smard_coordinator = coordinator_for(smard)
    await entsoe_coordinator.async_refresh()
    await smard_coordinator.async_refresh()
    assert entsoe_coordinator.error_category is None
    assert smard_coordinator.error_category is not None
    assert smard_coordinator.error_category.value == "rate_limit"
    entsoe.calls.clear()
    smard.calls.clear()

    await entsoe_coordinator.async_refresh()
    await smard_coordinator.async_refresh()

    assert entsoe.calls == [TOMORROW]
    assert smard.calls == []
    assert entsoe_coordinator.error_category is None


async def test_only_an_entsoe_authentication_failure_starts_reauth(
    hass: HomeAssistant,
    coordinator_for: Callable[[PriceSource], ElectricityPricesDataUpdateCoordinator],
) -> None:
    """Another source's rejected credentials are a plain failure, not a reauth."""
    smard = FakeUpstream(DataSource.SMARD)
    smard.fail_all(PriceAuthenticationError("denied"))
    smard_coordinator = coordinator_for(smard)

    await smard_coordinator.async_refresh()
    await hass.async_block_till_done()

    assert smard_coordinator.error_category is not None
    assert hass.config_entries.flow.async_progress_by_handler(DOMAIN) == []

    entsoe = FakeUpstream(DataSource.ENTSOE)
    entsoe.fail_all(PriceAuthenticationError("denied"))

    await coordinator_for(entsoe).async_refresh()
    await hass.async_block_till_done()

    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
