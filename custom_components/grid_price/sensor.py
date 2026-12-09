"""Grid Price current-price sensor."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

from .entity import GridPriceEntity

if TYPE_CHECKING:
    from datetime import datetime

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import GridPriceDataUpdateCoordinator
    from .data import GridPriceConfigEntry
    from .price_models import PriceInterval

ENTITY_DESCRIPTIONS = (
    SensorEntityDescription(
        key="current_price",
        name="Current price",
        icon="mdi:currency-eur",
        native_unit_of_measurement="EUR/kWh",
        device_class=SensorDeviceClass.MONETARY,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001 Unused function argument: `hass`
    entry: GridPriceConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensor platform."""
    async_add_entities(
        GridPriceSensor(
            coordinator=entry.runtime_data.coordinator,
            entity_description=entity_description,
        )
        for entity_description in ENTITY_DESCRIPTIONS
    )


class GridPriceSensor(GridPriceEntity, SensorEntity):
    """Current wholesale price sensor."""

    def __init__(
        self,
        coordinator: GridPriceDataUpdateCoordinator,
        entity_description: SensorEntityDescription,
    ) -> None:
        """Initialize the sensor class."""
        super().__init__(coordinator)
        self.entity_description = entity_description

        self._cancel_timer = None

    async def async_added_to_hass(self) -> None:
        """Schedule local interval advancement."""
        await super().async_added_to_hass()
        self._schedule_next_update()

    async def async_will_remove_from_hass(self) -> None:
        """Cancel local interval advancement."""
        if self._cancel_timer is not None:
            self._cancel_timer()
            self._cancel_timer = None
        await super().async_will_remove_from_hass()

    def _schedule_next_update(self) -> None:
        interval = self._current_interval()
        if interval is None:
            return
        self._cancel_timer = async_track_point_in_utc_time(
            self.hass,
            self._async_interval_expired,
            interval.end,
        )

    async def _async_interval_expired(self, _now: datetime) -> None:
        """Refresh the sensor at an interval boundary."""
        self._cancel_timer = None
        self.async_write_ha_state()
        self._schedule_next_update()

    def _current_interval(self) -> PriceInterval | None:
        if not self.coordinator.data:
            return None
        now = dt_util.utcnow()
        for schedule in self.coordinator.data:
            for interval in schedule.intervals:
                if interval.start <= now < interval.end:
                    return interval
        return None

    @property
    def native_value(self) -> float | None:
        """Return the current decimal price or unavailable."""
        interval = self._current_interval()
        return float(interval.price) if interval is not None else None
