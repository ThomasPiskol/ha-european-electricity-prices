"""Grid Price sensors."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

from .data import entry_auction
from .entity import GridPriceEntity
from .refresh import RefreshStatus

if TYPE_CHECKING:
    from datetime import datetime

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .data import GridPriceConfigEntry
    from .price_models import PriceInterval
    from .refresh import ErrorCategory

PRICE_DESCRIPTION = SensorEntityDescription(
    key="current_price",
    name="Current price",
    icon="mdi:currency-eur",
    native_unit_of_measurement="EUR/kWh",
    device_class=SensorDeviceClass.MONETARY,
)
REFRESH_STATUS_DESCRIPTION = SensorEntityDescription(
    key="refresh_status",
    name="Refresh status",
    translation_key="refresh_status",
    device_class=SensorDeviceClass.ENUM,
    options=[status.value for status in RefreshStatus],
    entity_category=EntityCategory.DIAGNOSTIC,
)
LAST_REFRESH_DESCRIPTION = SensorEntityDescription(
    key="last_successful_refresh",
    name="Last successful refresh",
    device_class=SensorDeviceClass.TIMESTAMP,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001 Unused function argument: `hass`
    entry: GridPriceConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensor platform."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        [
            GridPriceSensor(coordinator, PRICE_DESCRIPTION),
            RefreshStatusSensor(coordinator, REFRESH_STATUS_DESCRIPTION),
            LastSuccessfulRefreshSensor(coordinator, LAST_REFRESH_DESCRIPTION),
        ]
    )


class GridPriceSensor(GridPriceEntity, SensorEntity):
    """Current wholesale price sensor."""

    _cancel_timer = None

    async def async_added_to_hass(self) -> None:
        """Schedule local interval advancement."""
        await super().async_added_to_hass()
        self._schedule_next_update()

    async def async_will_remove_from_hass(self) -> None:
        """Cancel local interval advancement."""
        self._cancel_next_update()
        await super().async_will_remove_from_hass()

    def _cancel_next_update(self) -> None:
        if self._cancel_timer is not None:
            self._cancel_timer()
            self._cancel_timer = None

    def _schedule_next_update(self) -> None:
        """Wake at the next time the known coverage changes, without any fetch."""
        self._cancel_next_update()
        now = dt_util.utcnow()
        boundaries = [
            boundary
            for schedule in self.coordinator.data or ()
            for interval in schedule.intervals
            for boundary in (interval.start, interval.end)
            if boundary > now
        ]
        if boundaries:
            self._cancel_timer = async_track_point_in_utc_time(
                self.hass,
                self._async_boundary_reached,
                min(boundaries),
            )

    async def _async_boundary_reached(self, _now: datetime) -> None:
        """Refresh the sensor at an interval boundary."""
        self._cancel_timer = None
        self.async_write_ha_state()
        self._schedule_next_update()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Pick up new coverage, including after a period without any."""
        self._schedule_next_update()
        super()._handle_coordinator_update()

    def _current_interval(self) -> PriceInterval | None:
        now = dt_util.utcnow()
        for schedule in self.coordinator.data or ():
            for interval in schedule.intervals:
                if interval.start <= now < interval.end:
                    return interval
        return None

    @property
    def available(self) -> bool:
        """Report unavailable unless an interval covers the present."""
        return self._current_interval() is not None

    @property
    def native_value(self) -> float | None:
        """Return the current decimal price or unavailable."""
        interval = self._current_interval()
        return float(interval.price) if interval is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """Return the day-ahead auction the price comes from."""
        return {"auction": entry_auction(self.coordinator.config_entry).value}


class RefreshStatusSensor(GridPriceEntity, SensorEntity):
    """Refresh health, separate from whether known prices still cover now."""

    @property
    def native_value(self) -> str:
        """Return ok, pending or error."""
        return self.coordinator.refresh_status.value

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        """Return the safe error category, or None without a current failure."""
        category: ErrorCategory | None = self.coordinator.error_category
        return {"error_category": category.value if category else None}


class LastSuccessfulRefreshSensor(GridPriceEntity, SensorEntity):
    """Time of the latest fully successful refresh, restored across restarts."""

    @property
    def native_value(self) -> datetime | None:
        """Return the latest successful refresh time."""
        return self.coordinator.last_successful_refresh
