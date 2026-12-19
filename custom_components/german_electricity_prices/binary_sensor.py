"""German Electricity Prices binary sensors."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.util import dt as dt_util

from .entity import ElectricityPricesScheduleEntity
from .price_stats import tomorrow_is_complete

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .data import ElectricityPricesConfigEntry

TOMORROW_DESCRIPTION = BinarySensorEntityDescription(
    key="tomorrow_data_available",
    translation_key="tomorrow_data_available",
    icon="mdi:calendar-clock",
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001 Unused function argument: `hass`
    entry: ElectricityPricesConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the binary sensor platform."""
    async_add_entities([TomorrowDataAvailableSensor(entry, TOMORROW_DESCRIPTION)])


class TomorrowDataAvailableSensor(ElectricityPricesScheduleEntity, BinarySensorEntity):
    """Whether a complete combined schedule is known for the next delivery day."""

    @property
    def is_on(self) -> bool:
        """Return whether the combined schedule covers tomorrow; health is separate."""
        return tomorrow_is_complete(self._schedules, dt_util.utcnow())
