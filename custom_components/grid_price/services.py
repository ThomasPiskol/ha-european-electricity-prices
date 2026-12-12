"""Grid Price actions."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .price_models import DE_LU

if TYPE_CHECKING:
    from datetime import date

    from homeassistant.core import HomeAssistant, ServiceCall

    from .data import GridPriceConfigEntry
    from .price_models import PriceInterval, PriceSchedule

SERVICE_GET_PRICES = "get_prices"
ATTR_CONFIG_ENTRY_ID = "config_entry_id"
ATTR_DAY = "day"
DAY_OFFSETS = {"today": 0, "tomorrow": 1}

GET_PRICES_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required(ATTR_DAY): cv.string,
    }
)


def async_setup_services(hass: HomeAssistant) -> None:
    """Register actions independently of loaded entries."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_PRICES,
        _async_get_prices,
        schema=GET_PRICES_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )


def _loaded_entry(hass: HomeAssistant, entry_id: str) -> GridPriceConfigEntry:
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


def _interval_data(interval: PriceInterval) -> dict[str, Any]:
    return {
        "start": dt_util.as_utc(interval.start).isoformat(),
        "end": dt_util.as_utc(interval.end).isoformat(),
        "price": float(interval.price),
    }


def _response(schedule: PriceSchedule, entry: GridPriceConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data.coordinator
    last_success = coordinator.last_successful_refresh
    category = coordinator.error_category
    return {
        "zone": schedule.zone.code,
        "delivery_date": schedule.delivery_date.isoformat(),
        "timezone": schedule.zone.timezone.key,
        "currency": schedule.zone.currency,
        "unit": f"{schedule.zone.currency}/kWh",
        "status": schedule.status.value,
        "refresh_status": coordinator.refresh_status.value,
        "last_successful_refresh": (
            dt_util.as_utc(last_success).isoformat() if last_success else None
        ),
        "error_category": category.value if category else None,
        "intervals": [
            _interval_data(interval)
            for interval in sorted(schedule.intervals, key=lambda i: i.start)
        ],
    }


async def _async_get_prices(call: ServiceCall) -> dict[str, Any]:
    """Return a delivery day from the cache; this never contacts ENTSO-E."""
    entry = _loaded_entry(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    delivery_date = _delivery_date(call.data[ATTR_DAY])
    schedule = next(
        (
            item
            for item in entry.runtime_data.coordinator.data
            if item.delivery_date == delivery_date
        ),
        None,
    )
    if schedule is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="no_schedule",
            translation_placeholders={"delivery_date": delivery_date.isoformat()},
        )
    return _response(schedule, entry)
