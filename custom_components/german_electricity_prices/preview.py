"""Live preview of the dynamic tariff while a surcharge is added or edited."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .price_stats import breakdown_data, current_interval
from .tariff import SurchargeError, SurchargeProblem

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .config_flow import ElectricityPricesOptionsFlow

NO_CURRENT_PRICE = "No current price is known yet."


def async_setup_preview(hass: HomeAssistant) -> None:
    """Register the websocket command that the generic flow preview calls."""
    websocket_api.async_register_command(hass, ws_start_preview)


def form_errors(error: SurchargeError) -> dict[str, str]:
    """Place a validation problem on the form field it belongs to."""
    if error.problem in (SurchargeProblem.EMPTY_NAME, SurchargeProblem.DUPLICATE_NAME):
        return {"name": error.problem.value}
    if error.problem in (
        SurchargeProblem.INVALID_VALUE,
        SurchargeProblem.PERCENTAGE_OUT_OF_RANGE,
    ):
        return {"value": error.problem.value}
    return {"base": "invalid_surcharges"}


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/start_preview",
        vol.Required("flow_id"): str,
        vol.Required("flow_type"): "options_flow",
        vol.Required("user_input"): dict,
    }
)
@websocket_api.async_response
async def ws_start_preview(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Preview the current interval's tariff with the surcharge being entered."""
    flow: ElectricityPricesOptionsFlow | None = (
        hass.config_entries.options._progress.get(  # noqa: SLF001
            msg["flow_id"]
        )
    )
    if flow is None:
        connection.send_error(msg["id"], "not_found", "Flow not found")
        return

    user_input = msg["user_input"]
    if user_input.get("value") in (None, ""):
        # Nothing to calculate until the operator has typed a value.
        _accept(connection, msg)
        return
    try:
        surcharges = flow.surcharges_with(user_input)
    except SurchargeError as error:
        connection.send_message(
            {
                "id": msg["id"],
                "type": websocket_api.TYPE_RESULT,
                "success": False,
                "error": {"code": "invalid_user_input", "message": form_errors(error)},
            }
        )
        return

    entry = flow.config_entry
    interval = (
        current_interval(entry.runtime_data.combined_schedules, dt_util.utcnow())
        if entry.state is ConfigEntryState.LOADED
        else None
    )
    _accept(connection, msg)
    if interval is None:
        event: dict[str, Any] = {"error": await _no_current_price(hass)}
    else:
        breakdown = breakdown_data(interval, surcharges)
        event = {
            "state": str(breakdown["price"]),
            "domain": "sensor",
            "attributes": {
                "friendly_name": await _price_name(hass),
                "unit_of_measurement": "EUR/kWh",
                "day_ahead_price": breakdown["day_ahead_price"],
                "surcharges": breakdown["surcharges"],
            },
        }
    connection.send_message(websocket_api.event_message(msg["id"], event))


def _accept(connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Confirm the subscription; a one-shot preview has nothing to unsubscribe."""
    connection.subscriptions[msg["id"]] = lambda: None
    connection.send_result(msg["id"])


async def _no_current_price(hass: HomeAssistant) -> str:
    translations = await async_get_translations(
        hass, hass.config.language, "options", [DOMAIN]
    )
    return translations.get(
        f"component.{DOMAIN}.options.error.no_current_price", NO_CURRENT_PRICE
    )


async def _price_name(hass: HomeAssistant) -> str:
    """Name the preview row like the current price sensor."""
    translations = await async_get_translations(
        hass, hass.config.language, "entity", [DOMAIN]
    )
    return translations.get(
        f"component.{DOMAIN}.entity.sensor.current_price.name", "Current price"
    )
