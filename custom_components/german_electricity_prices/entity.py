"""German Electricity Prices entity base."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

from .price_stats import next_change

if TYPE_CHECKING:
    from datetime import datetime

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.helpers.entity import EntityDescription

    from .data import ElectricityPricesConfigEntry
    from .price_models import PriceSchedule
    from .price_source import DataSource


def entity_unique_id(
    entry: ConfigEntry, key: str, data_source: DataSource | None = None
) -> str:
    """
    Return the registry identity of an entry's entity.

    It is made of the entry, market and key. An entity of one data source also
    carries the source, so that the same key exists once per source.
    """
    if data_source is None:
        return f"{entry.entry_id}-{entry.unique_id}-{key}"
    return f"{entry.entry_id}-{entry.unique_id}-{data_source.value}-{key}"


class ElectricityPricesEntity(Entity):
    """
    An entity of one data source, or of the combination of all of them.

    A data source's entity depends only on that source's coordinator. The
    combined entity listens to every coordinator and reads the combined price
    schedule.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        entry: ElectricityPricesConfigEntry,
        entity_description: EntityDescription,
        data_source: DataSource | None = None,
    ) -> None:
        """Initialize for the combination, or for one of the entry's data sources."""
        self.entity_description = entity_description
        self._entry = entry
        self._data_source = data_source
        coordinators = entry.runtime_data.coordinators
        if data_source is not None:
            coordinators = tuple(
                coordinator
                for coordinator in coordinators
                if coordinator.data_source is data_source
            )
            self._attr_translation_placeholders = {
                "data_source": data_source.display_name
            }
        self._coordinators = coordinators
        self._attr_attribution = "; ".join(
            coordinator.attribution for coordinator in coordinators
        )
        self._attr_unique_id = entity_unique_id(
            entry, entity_description.key, data_source
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(entry.domain, entry.entry_id)},
            name="German Electricity Prices",
            model="DE-LU day-ahead prices",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _schedules(self) -> tuple[PriceSchedule, ...]:
        """Return the known prices this entity reports, whatever the refresh health."""
        if self._data_source is None:
            return self._entry.runtime_data.combined_schedules
        return self._coordinators[0].data or ()

    @property
    def available(self) -> bool:
        """Report known data separately from refresh health (see the ADR)."""
        return True

    async def async_added_to_hass(self) -> None:
        """Follow every coordinator the entity depends on."""
        await super().async_added_to_hass()
        for coordinator in self._coordinators:
            self.async_on_remove(
                coordinator.async_add_listener(self._handle_coordinator_update)
            )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Write the state after one of the coordinators updated."""
        self.async_write_ha_state()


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
            next_change(self._schedules, dt_util.utcnow()),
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
