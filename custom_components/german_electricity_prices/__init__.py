"""German Electricity Prices Home Assistant integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import Platform
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryError,
    ConfigEntryNotReady,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.loader import async_get_loaded_integration

from .const import CONF_SECURITY_TOKEN, DOMAIN
from .coordinator import ElectricityPricesDataUpdateCoordinator
from .data import (
    ElectricityPricesConfigEntry,
    ElectricityPricesData,
    entry_retry_state,
    entry_source_priority,
    entry_surcharges,
    pop_prefetched,
    pop_verified,
    store_verified,
)
from .energy_charts_client import EnergyChartsPriceClient
from .entity import entity_unique_id
from .price_cache import PriceCache, async_remove_caches
from .price_client import EntsoePriceClient
from .price_source import DataSource
from .services import async_setup_services
from .smard_client import SmardPriceClient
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
    sources = _price_sources(hass, entry)
    await _async_remove_unselected_sources(hass, entry, sources)
    coordinators = tuple(
        ElectricityPricesDataUpdateCoordinator(
            hass,
            entry,
            source,
            PriceCache(hass, entry.entry_id, source.data_source),
            entry_retry_state(hass, entry, source.data_source),
        )
        for source in sources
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
    outcomes = [await _async_first_refresh(coordinator) for coordinator in coordinators]
    await _async_settle_failed_first_refreshes(hass, entry, coordinators, outcomes)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def _async_remove_unselected_sources(
    hass: HomeAssistant,
    entry: ElectricityPricesConfigEntry,
    selected: tuple[PriceSource, ...],
) -> None:
    """
    Delete what the data sources the entry no longer uses left behind.

    This runs while the entry is not loaded, after the options flow removed a
    source: its entities leave the entity registry and its cache is deleted.
    Doing it here also finishes a removal that an earlier reload did not.
    """
    kept = {source.data_source for source in selected}
    registry = er.async_get(hass)
    for data_source in DataSource:
        if data_source in kept:
            continue
        prefix = entity_unique_id(entry, "", data_source)
        for registered in er.async_entries_for_config_entry(registry, entry.entry_id):
            if registered.unique_id.startswith(prefix):
                registry.async_remove(registered.entity_id)
        await PriceCache(hass, entry.entry_id, data_source).async_remove()
        hass.data.get(DOMAIN, {}).get(entry.entry_id, {}).pop(data_source, None)


async def _async_first_refresh(
    coordinator: ElectricityPricesDataUpdateCoordinator,
) -> ConfigEntryNotReady | ConfigEntryAuthFailed | None:
    """Run the first refresh of one data source and return how it failed, if so."""
    try:
        # https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
        await coordinator.async_config_entry_first_refresh()
    except (ConfigEntryNotReady, ConfigEntryAuthFailed) as error:
        return error
    return None


async def _async_settle_failed_first_refreshes(
    hass: HomeAssistant,
    entry: ElectricityPricesConfigEntry,
    coordinators: tuple[ElectricityPricesDataUpdateCoordinator, ...],
    outcomes: list[ConfigEntryNotReady | ConfigEntryAuthFailed | None],
) -> None:
    """
    Fail setup only when no data source works, so sources stay independent.

    A failed data source keeps retrying on its own; a rejected ENTSO-E token
    starts reauth while the other data sources keep running.
    """
    failures = [error for error in outcomes if error is not None]
    if not failures:
        return
    if len(failures) == len(coordinators):
        auth = [error for error in failures if isinstance(error, ConfigEntryAuthFailed)]
        raise (auth or failures)[0]
    for coordinator, error in zip(coordinators, outcomes, strict=True):
        if error is not None:
            coordinator.retry_after_failed_setup()
    if any(isinstance(error, ConfigEntryAuthFailed) for error in failures):
        entry.async_start_reauth(hass)


def _price_sources(
    hass: HomeAssistant, entry: ElectricityPricesConfigEntry
) -> tuple[PriceSource, ...]:
    """Return a client per data source of the entry, most preferred first."""
    priority = entry_source_priority(entry)
    if not priority:
        msg = "The stored data sources are invalid"
        raise ConfigEntryError(msg)
    session = async_get_clientsession(hass)
    sources: list[PriceSource] = []
    for data_source in priority:
        if data_source is DataSource.ENTSOE:
            token = entry.data.get(CONF_SECURITY_TOKEN)
            if not token:
                msg = "The ENTSO-E security token is missing"
                raise ConfigEntryAuthFailed(msg)
            sources.append(EntsoePriceClient(token, session))
        elif data_source is DataSource.SMARD:
            sources.append(SmardPriceClient(session))
        else:
            sources.append(EnergyChartsPriceClient(session))
    return tuple(sources)


def _settings_changed(entry: ElectricityPricesConfigEntry) -> bool:
    """Tell whether the entry's data sources or surcharges changed since loading."""
    if entry_source_priority(entry) != tuple(
        coordinator.data_source for coordinator in entry.runtime_data.coordinators
    ):
        return True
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
    if unloaded and _settings_changed(entry):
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
