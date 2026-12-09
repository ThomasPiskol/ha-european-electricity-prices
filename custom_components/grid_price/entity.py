"""Grid Price entity base."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION
from .coordinator import GridPriceDataUpdateCoordinator


class GridPriceEntity(CoordinatorEntity[GridPriceDataUpdateCoordinator]):
    """Grid Price coordinator entity."""

    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: GridPriceDataUpdateCoordinator) -> None:
        """Initialize."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        market_id = coordinator.config_entry.unique_id
        self._attr_unique_id = f"{entry_id}-{market_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={
                (
                    coordinator.config_entry.domain,
                    coordinator.config_entry.entry_id,
                ),
            },
        )
