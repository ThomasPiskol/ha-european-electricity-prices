"""Config flow for Grid Price."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from typing import TYPE_CHECKING

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import CONF_SECURITY_TOKEN, DOMAIN
from .price_client import (
    EntsoeAmbiguousDataError,
    EntsoeAuthenticationError,
    EntsoeCommunicationError,
    EntsoeInvalidDocumentError,
    EntsoePriceClient,
    EntsoeRateLimitError,
    EntsoeRequestError,
)
from .price_models import DE_LU, PriceSchedule

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def async_fetch_delivery_days(
    hass: HomeAssistant, token: str
) -> tuple[PriceSchedule, ...]:
    """Fetch today and tomorrow for DE-LU."""
    now = datetime.now(DE_LU.timezone)
    today = now.date()
    start = datetime.combine(today, time.min, DE_LU.timezone).astimezone(UTC)
    end = datetime.combine(
        today + timedelta(days=2), time.min, DE_LU.timezone
    ).astimezone(UTC)
    client = EntsoePriceClient(token, async_get_clientsession(hass))
    return await client.async_fetch(DE_LU, start, end)


class GridPriceFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure Grid Price."""

    VERSION = 1

    async def async_step_reauth(
        self, _entry_data: dict
    ) -> config_entries.ConfigFlowResult:
        """Start reauthentication without changing the entry identity."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Replace credentials and retain the stable market identity."""
        errors = {}
        if user_input is not None:
            try:
                await async_fetch_delivery_days(
                    self.hass, user_input[CONF_SECURITY_TOKEN]
                )
            except EntsoeAuthenticationError:
                errors["base"] = "auth"
            except EntsoeCommunicationError:
                errors["base"] = "connection"
            except EntsoeRateLimitError:
                errors["base"] = "rate_limit"
            except EntsoeInvalidDocumentError, EntsoeAmbiguousDataError:
                errors["base"] = "invalid_data"
            except EntsoeRequestError:
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    self._reauth_entry,
                    data_updates=user_input,
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SECURITY_TOKEN): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_user(
        self,
        user_input: dict | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Handle a flow initialized by the user."""
        errors = {}
        if user_input is not None:
            try:
                await async_fetch_delivery_days(
                    self.hass, user_input[CONF_SECURITY_TOKEN]
                )
            except EntsoeAuthenticationError:
                errors["base"] = "auth"
            except EntsoeCommunicationError:
                errors["base"] = "connection"
            except EntsoeRateLimitError:
                errors["base"] = "rate_limit"
            except EntsoeInvalidDocumentError, EntsoeAmbiguousDataError:
                errors["base"] = "invalid_data"
            except EntsoeRequestError:
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(DE_LU.eic)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="DE-LU day-ahead prices",
                    data=user_input,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SECURITY_TOKEN,
                        default=(user_input or {}).get(
                            CONF_SECURITY_TOKEN, vol.UNDEFINED
                        ),
                    ): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD),
                    ),
                },
            ),
            errors=errors,
        )
