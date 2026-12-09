"""Grid Price Home Assistant integration."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.const import Platform
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.loader import async_get_loaded_integration

from .const import CONF_SECURITY_TOKEN, DOMAIN, LOGGER
from .coordinator import GridPriceDataUpdateCoordinator
from .data import GridPriceConfigEntry, GridPriceData
from .price_client import EntsoePriceClient

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import GridPriceConfigEntry

PLATFORMS: list[Platform] = [Platform.SENSOR]


# https://developers.home-assistant.io/docs/config_entries_index/#setting-up-an-entry
async def async_setup_entry(hass: HomeAssistant, entry: GridPriceConfigEntry) -> bool:
    """Set up this integration using UI."""
    coordinator = GridPriceDataUpdateCoordinator(
        hass=hass,
        logger=LOGGER,
        name=DOMAIN,
        update_interval=timedelta(hours=1),
        config_entry=entry,
    )
    entry.runtime_data = GridPriceData(
        client=EntsoePriceClient(
            entry.data[CONF_SECURITY_TOKEN],
            session=async_get_clientsession(hass),
        ),
        integration=async_get_loaded_integration(hass, entry.domain),
        coordinator=coordinator,
    )

    # https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
    await coordinator.async_config_entry_first_refresh()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(
    hass: HomeAssistant,
    entry: GridPriceConfigEntry,
) -> bool:
    """Handle removal of an entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
