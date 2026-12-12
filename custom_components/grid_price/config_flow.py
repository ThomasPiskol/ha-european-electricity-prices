"""Config flow for Grid Price."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from typing import TYPE_CHECKING

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import CONF_AUCTION, CONF_SECURITY_TOKEN, DOMAIN
from .data import entry_auction
from .price_client import (
    EntsoeAmbiguousDataError,
    EntsoeAuthenticationError,
    EntsoeCommunicationError,
    EntsoeInvalidDocumentError,
    EntsoePriceClient,
    EntsoeRateLimitError,
    EntsoeRequestError,
)
from .price_models import DE_LU, Auction, PriceSchedule

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


AUCTION_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[auction.value for auction in Auction],
        translation_key=CONF_AUCTION,
    )
)


async def async_fetch_delivery_days(
    hass: HomeAssistant, token: str, auction: Auction
) -> tuple[PriceSchedule, ...]:
    """Fetch today and tomorrow for DE-LU."""
    now = datetime.now(DE_LU.timezone)
    today = now.date()
    start = datetime.combine(today, time.min, DE_LU.timezone).astimezone(UTC)
    end = datetime.combine(
        today + timedelta(days=2), time.min, DE_LU.timezone
    ).astimezone(UTC)
    client = EntsoePriceClient(token, async_get_clientsession(hass), auction)
    return await client.async_fetch(DE_LU, start, end)


async def async_validate(
    hass: HomeAssistant, token: str, auction: Auction
) -> dict[str, str]:
    """Return form errors of a test fetch, empty if the settings work."""
    try:
        await async_fetch_delivery_days(hass, token, auction)
    except EntsoeAuthenticationError:
        return {"base": "auth"}
    except EntsoeCommunicationError:
        return {"base": "connection"}
    except EntsoeRateLimitError:
        return {"base": "rate_limit"}
    except EntsoeInvalidDocumentError, EntsoeAmbiguousDataError:
        return {"base": "invalid_data"}
    except EntsoeRequestError:
        return {"base": "unknown"}
    return {}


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
            errors = await async_validate(
                self.hass,
                user_input[CONF_SECURITY_TOKEN],
                entry_auction(self._reauth_entry),
            )
            if not errors:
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
            auction = Auction(user_input.get(CONF_AUCTION, Auction.SDAC))
            errors = await async_validate(
                self.hass, user_input[CONF_SECURITY_TOKEN], auction
            )
            if not errors:
                await self.async_set_unique_id(DE_LU.eic)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="DE-LU day-ahead prices",
                    data={CONF_SECURITY_TOKEN: user_input[CONF_SECURITY_TOKEN]},
                    options={CONF_AUCTION: auction.value},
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
                    vol.Required(
                        CONF_AUCTION,
                        default=(user_input or {}).get(CONF_AUCTION, Auction.SDAC),
                    ): AUCTION_SELECTOR,
                },
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        _config_entry: config_entries.ConfigEntry,
    ) -> GridPriceOptionsFlow:
        """Allow changing the day-ahead auction."""
        return GridPriceOptionsFlow()


class GridPriceOptionsFlow(config_entries.OptionsFlowWithReload):
    """Change the day-ahead auction of an existing entry."""

    async def async_step_init(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Validate the selected auction before storing it."""
        errors = {}
        if user_input is not None:
            auction = Auction(user_input[CONF_AUCTION])
            errors = await async_validate(
                self.hass, self.config_entry.data[CONF_SECURITY_TOKEN], auction
            )
            if not errors:
                return self.async_create_entry(data={CONF_AUCTION: auction.value})

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_AUCTION,
                        default=(user_input or {}).get(
                            CONF_AUCTION, entry_auction(self.config_entry)
                        ),
                    ): AUCTION_SELECTOR,
                }
            ),
            errors=errors,
        )
