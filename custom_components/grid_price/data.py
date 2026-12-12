"""Runtime types for Grid Price."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .const import CONF_AUCTION, DOMAIN
from .price_models import Auction
from .refresh import RetryState

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.loader import Integration

    from .coordinator import GridPriceDataUpdateCoordinator
    from .price_client import EntsoePriceClient


type GridPriceConfigEntry = ConfigEntry[GridPriceData]


@dataclass
class GridPriceData:
    """Shared Grid Price runtime data."""

    client: EntsoePriceClient
    coordinator: GridPriceDataUpdateCoordinator
    integration: Integration


def entry_auction(entry: ConfigEntry) -> Auction:
    """Return the entry's selected auction, SDAC unless chosen otherwise."""
    return Auction(entry.options.get(CONF_AUCTION, Auction.SDAC))


def entry_retry_state(hass: HomeAssistant, entry: ConfigEntry) -> RetryState:
    """Share request limits even when the entry has no loaded coordinator."""
    return hass.data.setdefault(DOMAIN, {}).setdefault(entry.entry_id, RetryState())
