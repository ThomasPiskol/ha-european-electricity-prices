"""European Electricity Prices Home Assistant integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import Platform
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.loader import async_get_loaded_integration

from .const import CONF_SECURITY_TOKEN, DOMAIN, LOGGER
from .coordinator import ElectricityPricesDataUpdateCoordinator
from .data import (
    ElectricityPricesConfigEntry,
    ElectricityPricesData,
    entry_auction,
    entry_retry_state,
    pop_prefetched,
)
from .price_cache import PriceCache
from .price_client import EntsoePriceClient
from .services import async_setup_services

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType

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
    auction = entry_auction(entry)
    client = EntsoePriceClient(
        entry.data[CONF_SECURITY_TOKEN],
        session=async_get_clientsession(hass),
        auction=auction,
    )
    coordinator = ElectricityPricesDataUpdateCoordinator(
        hass=hass,
        logger=LOGGER,
        name=DOMAIN,
        config_entry=entry,
        client=client,
        cache=PriceCache(hass, entry.entry_id, auction),
        retry=entry_retry_state(hass, entry),
    )
    entry.runtime_data = ElectricityPricesData(
        client=client,
        integration=async_get_loaded_integration(hass, entry.domain),
        coordinator=coordinator,
    )

    await coordinator.async_restore()
    await coordinator.async_adopt(pop_prefetched(hass, auction))
    # https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
    await coordinator.async_config_entry_first_refresh()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: ElectricityPricesConfigEntry,
) -> bool:
    """Unload platforms; the coordinator cancels its timer and the cache is kept."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(
    hass: HomeAssistant,
    entry: ElectricityPricesConfigEntry,
) -> None:
    """Delete everything this entry owns."""
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    await PriceCache(hass, entry.entry_id).async_remove()
