"""European Electricity Prices entity base."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import ATTRIBUTION
from .coordinator import ElectricityPricesDataUpdateCoordinator
from .price_stats import next_change

if TYPE_CHECKING:
    from datetime import datetime

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.helpers.entity import EntityDescription


def entity_unique_id(entry: ConfigEntry, key: str) -> str:
    """Return the registry identity of an entry's entity: entry, market and key."""
    return f"{entry.entry_id}-{entry.unique_id}-{key}"


class ElectricityPricesEntity(
    CoordinatorEntity[ElectricityPricesDataUpdateCoordinator]
):
    """European Electricity Prices coordinator entity."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: ElectricityPricesDataUpdateCoordinator,
        entity_description: EntityDescription,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self.entity_description = entity_description
        self._attr_unique_id = entity_unique_id(
            coordinator.config_entry, entity_description.key
        )
        self._attr_device_info = DeviceInfo(
            identifiers={
                (
                    coordinator.config_entry.domain,
                    coordinator.config_entry.entry_id,
                ),
            },
            name="European Electricity Prices",
            model="DE-LU day-ahead prices",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def available(self) -> bool:
        """Report known data separately from refresh health (see the ADR)."""
        return True


class ElectricityPricesScheduleEntity(ElectricityPricesEntity):
    """Entity derived from the cached schedule at the present instant."""

    _cancel_timer = None

    async def async_added_to_hass(self) -> None:
        """Schedule local recomputation."""
        await super().async_added_to_hass()
        self._schedule_next_update()

    async def async_will_remove_from_hass(self) -> None:
        """Cancel local recomputation."""
        self._cancel_next_update()
        await super().async_will_remove_from_hass()

    def _cancel_next_update(self) -> None:
        if self._cancel_timer is not None:
            self._cancel_timer()
            self._cancel_timer = None

    def _schedule_next_update(self) -> None:
        """Wake when known coverage or the Berlin delivery day changes, no fetch."""
        self._cancel_next_update()
        self._cancel_timer = async_track_point_in_utc_time(
            self.hass,
            self._async_boundary_reached,
            next_change(self.coordinator.data or (), dt_util.utcnow()),
        )

    async def _async_boundary_reached(self, _now: datetime) -> None:
        """Recompute the state at an interval or delivery-day boundary."""
        self._cancel_timer = None
        self.async_write_ha_state()
        self._schedule_next_update()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Pick up new coverage, including after a period without any."""
        self._schedule_next_update()
        super()._handle_coordinator_update()
