"""Runtime types for German Electricity Prices."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from .const import CONF_SURCHARGES, DOMAIN
from .refresh import RetryState
from .tariff import surcharges_from_options

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.loader import Integration

    from .coordinator import ElectricityPricesDataUpdateCoordinator
    from .price_client import EntsoePriceClient
    from .price_models import PriceSchedule
    from .tariff import Surcharge


type ElectricityPricesConfigEntry = ConfigEntry[ElectricityPricesData]


@dataclass
class ElectricityPricesData:
    """Shared German Electricity Prices runtime data."""

    client: EntsoePriceClient
    coordinator: ElectricityPricesDataUpdateCoordinator
    integration: Integration
    surcharges: tuple[Surcharge, ...]


def entry_surcharges(entry: ConfigEntry) -> tuple[Surcharge, ...]:
    """Return the entry's validated surcharges in configured order, if any."""
    return surcharges_from_options(entry.options.get(CONF_SURCHARGES))


def entry_retry_state(hass: HomeAssistant, entry: ConfigEntry) -> RetryState:
    """Share request limits even when the entry has no loaded coordinator."""
    return hass.data.setdefault(DOMAIN, {}).setdefault(entry.entry_id, RetryState())


PREFETCH_KEY = "prefetched"
VERIFIED_KEY = "verified"
PREFETCH_MAX_AGE = timedelta(minutes=2)


def _store(hass: HomeAssistant, key: str, schedules: tuple[PriceSchedule, ...]) -> None:
    hass.data.setdefault(DOMAIN, {})[key] = (datetime.now(UTC), schedules)


def _pop(hass: HomeAssistant, key: str) -> tuple[PriceSchedule, ...]:
    """Return fresh schedules, once."""
    stored = hass.data.setdefault(DOMAIN, {}).pop(key, None)
    if stored is None:
        return ()
    stored_at, schedules = stored
    if datetime.now(UTC) - stored_at > PREFETCH_MAX_AGE:
        return ()
    return schedules


def store_prefetched(hass: HomeAssistant, schedules: tuple[PriceSchedule, ...]) -> None:
    """Keep schedules the config flow just verified so setup need not refetch."""
    _store(hass, PREFETCH_KEY, schedules)


def pop_prefetched(hass: HomeAssistant) -> tuple[PriceSchedule, ...]:
    """Return fresh verified schedules, once."""
    return _pop(hass, PREFETCH_KEY)


def store_verified(hass: HomeAssistant, schedules: tuple[PriceSchedule, ...]) -> None:
    """Keep what this process already verified across a reload of the entry."""
    _store(hass, VERIFIED_KEY, schedules)


def pop_verified(hass: HomeAssistant) -> tuple[PriceSchedule, ...]:
    """Return schedules verified before a reload, once and only while fresh."""
    return _pop(hass, VERIFIED_KEY)
