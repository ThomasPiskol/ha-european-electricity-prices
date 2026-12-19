"""German Electricity Prices actions."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .chart_card import build_chart_card
from .const import DOMAIN
from .entity import entity_unique_id
from .price_models import DE_LU
from .price_source import DataSource
from .price_stats import interval_data

if TYPE_CHECKING:
    from datetime import date

    from homeassistant.core import HomeAssistant, ServiceCall

    from .coordinator import ElectricityPricesDataUpdateCoordinator
    from .data import ElectricityPricesConfigEntry
    from .price_models import PriceSchedule

SERVICE_GET_PRICES = "get_prices"
SERVICE_GET_CHART_CARD = "get_chart_card"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_DAY = "day"
ATTR_DATA_SOURCE = "data_source"
DAY_OFFSETS = {"today": 0, "tomorrow": 1}

GET_PRICES_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required(ATTR_DAY): cv.string,
        vol.Optional(ATTR_DATA_SOURCE): vol.Coerce(DataSource),
    }
)


GET_CHART_CARD_SCHEMA = vol.Schema({vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string})


def async_setup_services(hass: HomeAssistant) -> None:
    """Register actions independently of loaded entries."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_CHART_CARD,
        _async_get_chart_card,
        schema=GET_CHART_CARD_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_PRICES,
        _async_get_prices,
        schema=GET_PRICES_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )


def _loaded_entry(hass: HomeAssistant, entry_id: str) -> ElectricityPricesConfigEntry:
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="entry_not_found"
        )
    if entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="entry_not_loaded"
        )
    return entry


def _delivery_date(day: str) -> date:
    offset = DAY_OFFSETS.get(day)
    if offset is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="invalid_day"
        )
    return dt_util.utcnow().astimezone(DE_LU.timezone).date() + timedelta(days=offset)


def _refresh_health(
    coordinator: ElectricityPricesDataUpdateCoordinator,
) -> dict[str, Any]:
    last_success = coordinator.last_successful_refresh
    category = coordinator.error_category
    return {
        "data_source": coordinator.data_source.value,
        "refresh_status": coordinator.refresh_status.value,
        "last_successful_refresh": (
            dt_util.as_utc(last_success).isoformat() if last_success else None
        ),
        "error_category": category.value if category else None,
    }


def _response(
    schedule: PriceSchedule,
    entry: ElectricityPricesConfigEntry,
    coordinators: tuple[ElectricityPricesDataUpdateCoordinator, ...],
) -> dict[str, Any]:
    return {
        "zone": schedule.zone.code,
        "delivery_date": schedule.delivery_date.isoformat(),
        "timezone": schedule.zone.timezone.key,
        "currency": schedule.zone.currency,
        "unit": f"{schedule.zone.currency}/kWh",
        "status": schedule.status.value,
        "data_sources": [_refresh_health(coordinator) for coordinator in coordinators],
        "intervals": [
            interval_data(interval, entry.runtime_data.surcharges)
            for interval in sorted(schedule.intervals, key=lambda i: i.start)
        ],
    }


async def _async_get_chart_card(call: ServiceCall) -> dict[str, Any]:
    """Return a ready-to-paste chart card; this never contacts a data source."""
    entry = _loaded_entry(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    registry = er.async_get(call.hass)
    horizon, current = (
        registry.async_get_entity_id("sensor", DOMAIN, entity_unique_id(entry, key))
        for key in ("price_horizon", "current_price")
    )
    if horizon is None or current is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="chart_entities_not_found"
        )
    return {"card": build_chart_card(horizon, current, entry.runtime_data.surcharges)}


async def _async_get_prices(call: ServiceCall) -> dict[str, Any]:
    """Return a delivery day from the cache; this never contacts a data source."""
    entry = _loaded_entry(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    delivery_date = _delivery_date(call.data[ATTR_DAY])
    coordinators = entry.runtime_data.coordinators
    schedules = entry.runtime_data.combined_schedules
    if (data_source := call.data.get(ATTR_DATA_SOURCE)) is not None:
        coordinators = tuple(c for c in coordinators if c.data_source is data_source)
        if not coordinators:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="data_source_not_selected",
                translation_placeholders={"data_source": data_source.display_name},
            )
        schedules = coordinators[0].data or ()
    schedule = next(
        (item for item in schedules if item.delivery_date == delivery_date), None
    )
    if schedule is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="no_schedule",
            translation_placeholders={"delivery_date": delivery_date.isoformat()},
        )
    return _response(schedule, entry, coordinators)
