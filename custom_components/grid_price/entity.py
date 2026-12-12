"""Grid Price entity base."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import ATTRIBUTION
from .coordinator import GridPriceDataUpdateCoordinator

if TYPE_CHECKING:
    from homeassistant.helpers.entity import EntityDescription


class GridPriceEntity(CoordinatorEntity[GridPriceDataUpdateCoordinator]):
    """Grid Price coordinator entity."""

    _attr_attribution = ATTRIBUTION

    def __init__(
        self,
        coordinator: GridPriceDataUpdateCoordinator,
        entity_description: EntityDescription,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self.entity_description = entity_description
        entry_id = coordinator.config_entry.entry_id
        market_id = coordinator.config_entry.unique_id
        self._attr_unique_id = f"{entry_id}-{market_id}-{entity_description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={
                (
                    coordinator.config_entry.domain,
                    coordinator.config_entry.entry_id,
                ),
            },
        )

    @property
    def available(self) -> bool:
        """Report known data separately from refresh health (see the ADR)."""
        return True
