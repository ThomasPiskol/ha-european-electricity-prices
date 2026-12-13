"""European Electricity Prices sensors."""

from __future__ import annotations

from dataclasses import replace
from operator import attrgetter
from typing import TYPE_CHECKING

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.util import dt as dt_util

from .data import entry_auction
from .entity import ElectricityPricesEntity, ElectricityPricesScheduleEntity
from .price_models import DE_LU
from .price_stats import (
    chart_intervals,
    current_interval,
    interval_data,
    next_interval,
    price_horizon,
    today_statistics,
)
from .refresh import RefreshStatus

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime
    from decimal import Decimal

    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .coordinator import ElectricityPricesDataUpdateCoordinator
    from .data import ElectricityPricesConfigEntry
    from .price_models import PriceInterval
    from .price_stats import DailyStatistics
    from .refresh import ErrorCategory

PRICE_DESCRIPTION = SensorEntityDescription(
    key="current_price",
    translation_key="current_price",
    icon="mdi:currency-eur",
    native_unit_of_measurement=f"{DE_LU.currency}/kWh",
)
# Not a monetary device class: Home Assistant allows that only with the "total"
# state class and a plain currency unit, which cannot express a price per kWh.
# Only the current price feeds long-term statistics.
CURRENT_PRICE_DESCRIPTION = replace(
    PRICE_DESCRIPTION, state_class=SensorStateClass.MEASUREMENT
)
NEXT_PRICE_DESCRIPTION = replace(
    PRICE_DESCRIPTION, key="next_price", translation_key="next_price"
)
DAILY_STATISTICS: tuple[
    tuple[SensorEntityDescription, Callable[[DailyStatistics], Decimal]], ...
] = tuple(
    (
        replace(
            PRICE_DESCRIPTION,
            key=f"today_{name}_price",
            translation_key=f"today_{name}_price",
        ),
        statistic,
    )
    for name, statistic in (
        ("minimum", attrgetter("minimum")),
        ("maximum", attrgetter("maximum")),
        ("average", attrgetter("average")),
    )
)
PRICE_HORIZON_DESCRIPTION = SensorEntityDescription(
    key="price_horizon",
    translation_key="price_horizon",
    icon="mdi:calendar-end",
    device_class=SensorDeviceClass.TIMESTAMP,
)
REFRESH_STATUS_DESCRIPTION = SensorEntityDescription(
    key="refresh_status",
    translation_key="refresh_status",
    device_class=SensorDeviceClass.ENUM,
    options=[status.value for status in RefreshStatus],
    entity_category=EntityCategory.DIAGNOSTIC,
)
LAST_REFRESH_DESCRIPTION = SensorEntityDescription(
    key="last_successful_refresh",
    translation_key="last_successful_refresh",
    device_class=SensorDeviceClass.TIMESTAMP,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001 Unused function argument: `hass`
    entry: ElectricityPricesConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensor platform."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        [
            ElectricityPricesSensor(coordinator, CURRENT_PRICE_DESCRIPTION),
            NextPriceSensor(coordinator, NEXT_PRICE_DESCRIPTION),
            *(
                DailyStatisticSensor(coordinator, description, statistic)
                for description, statistic in DAILY_STATISTICS
            ),
            PriceHorizonSensor(coordinator, PRICE_HORIZON_DESCRIPTION),
            RefreshStatusSensor(coordinator, REFRESH_STATUS_DESCRIPTION),
            LastSuccessfulRefreshSensor(coordinator, LAST_REFRESH_DESCRIPTION),
        ]
    )


class ElectricityPricesSensor(ElectricityPricesScheduleEntity, SensorEntity):
    """Current wholesale price sensor."""

    def _current_interval(self) -> PriceInterval | None:
        return current_interval(self.coordinator.data or (), dt_util.utcnow())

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


class NextPriceSensor(ElectricityPricesScheduleEntity, SensorEntity):
    """Price of the interval that directly follows the current one."""

    @property
    def available(self) -> bool:
        """Report unavailable unless the next interval is known."""
        return self.native_value is not None

    @property
    def native_value(self) -> float | None:
        """Return the contiguous next price or unavailable."""
        interval = next_interval(self.coordinator.data or (), dt_util.utcnow())
        return float(interval.price) if interval is not None else None


class DailyStatisticSensor(ElectricityPricesScheduleEntity, SensorEntity):
    """A statistic of today's complete delivery day."""

    def __init__(
        self,
        coordinator: ElectricityPricesDataUpdateCoordinator,
        description: SensorEntityDescription,
        statistic: Callable[[DailyStatistics], Decimal],
    ) -> None:
        """Remember which statistic of the day to report."""
        super().__init__(coordinator, description)
        self._statistic = statistic

    @property
    def available(self) -> bool:
        """Report unavailable unless today's schedule is complete."""
        return self.native_value is not None

    @property
    def native_value(self) -> float | None:
        """Return the statistic, or unavailable without a complete day."""
        statistics = today_statistics(self.coordinator.data or (), dt_util.utcnow())
        return None if statistics is None else float(self._statistic(statistics))


class PriceHorizonSensor(ElectricityPricesScheduleEntity, SensorEntity):
    """Where known prices run out, with the price schedule for charts."""

    # About 17 KB for two days of quarter-hours exceeds the recorder's limit.
    _unrecorded_attributes = frozenset({"prices"})

    @property
    def native_value(self) -> datetime | None:
        """Return the end of the uninterrupted coverage, or unknown."""
        return price_horizon(self.coordinator.data or (), dt_util.utcnow())

    @property
    def extra_state_attributes(self) -> dict[str, list[dict[str, str | float]]]:
        """Return today's and tomorrow's cached intervals as the action does."""
        return {
            "prices": [
                interval_data(interval)
                for interval in chart_intervals(
                    self.coordinator.data or (), dt_util.utcnow()
                )
            ]
        }


class RefreshStatusSensor(ElectricityPricesEntity, SensorEntity):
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


class LastSuccessfulRefreshSensor(ElectricityPricesEntity, SensorEntity):
    """Time of the latest fully successful refresh, restored across restarts."""

    @property
    def native_value(self) -> datetime | None:
        """Return the latest successful refresh time."""
        return self.coordinator.last_successful_refresh
