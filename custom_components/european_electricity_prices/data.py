"""Runtime types for European Electricity Prices."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from .const import CONF_AUCTION, DOMAIN
from .price_models import Auction, PriceSchedule
from .refresh import RetryState

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.loader import Integration

    from .coordinator import ElectricityPricesDataUpdateCoordinator
    from .price_client import EntsoePriceClient


type ElectricityPricesConfigEntry = ConfigEntry[ElectricityPricesData]


@dataclass
class ElectricityPricesData:
    """Shared European Electricity Prices runtime data."""

    client: EntsoePriceClient
    coordinator: ElectricityPricesDataUpdateCoordinator
    integration: Integration


def entry_auction(entry: ConfigEntry) -> Auction:
    """Return the entry's selected auction, SDAC unless chosen otherwise."""
    return Auction(entry.options.get(CONF_AUCTION, Auction.SDAC))


def entry_retry_state(hass: HomeAssistant, entry: ConfigEntry) -> RetryState:
    """Share request limits even when the entry has no loaded coordinator."""
    return hass.data.setdefault(DOMAIN, {}).setdefault(entry.entry_id, RetryState())


PREFETCH_KEY = "prefetched"
PREFETCH_MAX_AGE = timedelta(minutes=2)


def store_prefetched(
    hass: HomeAssistant, auction: Auction, schedules: tuple[PriceSchedule, ...]
) -> None:
    """Keep schedules the config flow just verified so setup need not refetch."""
    hass.data.setdefault(DOMAIN, {})[PREFETCH_KEY] = (
        auction,
        datetime.now(UTC),
        schedules,
    )


def pop_prefetched(hass: HomeAssistant, auction: Auction) -> tuple[PriceSchedule, ...]:
    """Return fresh verified schedules of this auction, once."""
    stored = hass.data.setdefault(DOMAIN, {}).pop(PREFETCH_KEY, None)
    if stored is None:
        return ()
    stored_auction, fetched_at, schedules = stored
    if (
        stored_auction is not auction
        or datetime.now(UTC) - fetched_at > PREFETCH_MAX_AGE
    ):
        return ()
    return schedules
