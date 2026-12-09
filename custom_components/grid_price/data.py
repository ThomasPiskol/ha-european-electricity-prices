"""Runtime types for Grid Price."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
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
