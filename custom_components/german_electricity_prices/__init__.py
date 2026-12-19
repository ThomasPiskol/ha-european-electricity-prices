"""German Electricity Prices Home Assistant integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import Platform
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.loader import async_get_loaded_integration

from .const import CONF_SECURITY_TOKEN, DOMAIN
from .coordinator import ElectricityPricesDataUpdateCoordinator
from .data import (
    ElectricityPricesConfigEntry,
    ElectricityPricesData,
    entry_retry_state,
    entry_surcharges,
    pop_prefetched,
    pop_verified,
    store_verified,
)
from .price_cache import PriceCache, async_remove_caches
from .price_client import EntsoePriceClient
from .price_source import SOURCE_PRIORITY
from .services import async_setup_services
from .tariff import SurchargeError

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType

    from .price_source import PriceSource

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, _config: ConfigType) -> bool:
    """Register actions once, independent of any config entry."""
    async_setup_services(hass)
    return True


# https://developers.home-assistant.io/docs/config_entries_index/#setting-up-an-entry
async def async_setup_entry(
    hass: HomeAssistant, entry: ElectricityPricesConfigEntry
) -> bool:
    """Set up this integration using UI."""
    try:
        surcharges = entry_surcharges(entry)
    except SurchargeError as error:
        msg = f"The stored surcharges are invalid ({error})"
        raise ConfigEntryError(msg) from error
    coordinators = tuple(
        ElectricityPricesDataUpdateCoordinator(
            hass,
            entry,
            source,
            PriceCache(hass, entry.entry_id, source.data_source),
            entry_retry_state(hass, entry, source.data_source),
        )
        for source in _price_sources(hass, entry)
    )
    entry.runtime_data = ElectricityPricesData(
        coordinators=coordinators,
        integration=async_get_loaded_integration(hass, entry.domain),
        surcharges=surcharges,
    )

    for coordinator in coordinators:
        data_source = coordinator.data_source
        await coordinator.async_restore()
        coordinator.resume(pop_verified(hass, data_source))
        await coordinator.async_adopt(pop_prefetched(hass, data_source))
        # https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
        await coordinator.async_config_entry_first_refresh()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


def _price_sources(
    hass: HomeAssistant, entry: ElectricityPricesConfigEntry
) -> tuple[PriceSource, ...]:
    """Return the entry's data sources in source-priority order."""
    sources: list[PriceSource] = [
        EntsoePriceClient(
            entry.data[CONF_SECURITY_TOKEN],
            session=async_get_clientsession(hass),
        )
    ]
    return tuple(
        sorted(sources, key=lambda source: SOURCE_PRIORITY.index(source.data_source))
    )


def _surcharges_changed(entry: ElectricityPricesConfigEntry) -> bool:
    try:
        return entry_surcharges(entry) != entry.runtime_data.surcharges
    except SurchargeError:
        return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: ElectricityPricesConfigEntry,
) -> bool:
    """Unload platforms; the coordinator cancels its timer and the cache is kept."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded and _surcharges_changed(entry):
        # The reload that follows recalculates from the cache, so a data source
        # need not verify again what this process has already verified.
        for coordinator in entry.runtime_data.coordinators:
            store_verified(
                hass, coordinator.data_source, coordinator.verified_schedules()
            )
    return unloaded


async def async_remove_entry(
    hass: HomeAssistant,
    entry: ElectricityPricesConfigEntry,
) -> None:
    """Delete everything this entry owns."""
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    await async_remove_caches(hass, entry.entry_id)
