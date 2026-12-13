"""Config flow for European Electricity Prices."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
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
from .data import entry_auction, entry_retry_state, store_prefetched
from .price_client import (
    EntsoeAuthenticationError,
    EntsoeCommunicationError,
    EntsoeInvalidDocumentError,
    EntsoePriceClient,
    EntsoePriceError,
    EntsoeRateLimitError,
    EntsoeRequestError,
    EntsoeServerError,
)
from .price_models import DE_LU, Auction, PriceSchedule

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .refresh import RetryState


TOKEN_HELP_PLACEHOLDERS = {"transparency_url": "https://transparency.entsoe.eu/"}

AUCTION_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[auction.value for auction in Auction],
        translation_key=CONF_AUCTION,
    )
)


async def async_fetch_delivery_days(
    hass: HomeAssistant, token: str, auction: Auction
) -> tuple[PriceSchedule, ...]:
    """Fetch today and tomorrow for DE-LU concurrently."""
    today = datetime.now(DE_LU.timezone).date()
    client = EntsoePriceClient(token, async_get_clientsession(hass), auction)
    outcomes = await client.async_fetch_days(DE_LU, (today, today + timedelta(days=1)))
    schedules = []
    for outcome in outcomes.values():
        if isinstance(outcome, EntsoePriceError):
            raise outcome
        schedules.append(outcome)
    return tuple(schedules)


async def async_validate(
    hass: HomeAssistant, token: str, auction: Auction, retry: RetryState | None = None
) -> dict[str, str]:
    """Return form errors of a test fetch, empty if the settings work."""
    if retry and retry.not_before and datetime.now(UTC) < retry.not_before:
        return {"base": "rate_limit" if retry.rate_limited else "connection"}
    try:
        schedules = await async_fetch_delivery_days(hass, token, auction)
    except EntsoeAuthenticationError:
        reason = "auth"
    except EntsoeCommunicationError, EntsoeServerError:
        reason = "connection"
    except EntsoeRateLimitError as error:
        if retry:
            retry.defer_rate_limit(datetime.now(UTC), error)
        reason = "rate_limit"
    except EntsoeInvalidDocumentError:
        reason = "invalid_data"
    except EntsoeRequestError:
        reason = "unknown"
    else:
        store_prefetched(hass, auction, schedules)
        return {}
    return {"base": reason}


class ElectricityPricesFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure European Electricity Prices."""

    VERSION = 1

    async def async_step_reauth(
        self, _entry_data: dict
    ) -> config_entries.ConfigFlowResult:
        """Start reauthentication without changing the entry identity."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Replace credentials and retain the stable market identity."""
        errors = {}
        if user_input is not None:
            entry = self._get_reauth_entry()
            errors = await async_validate(
                self.hass,
                user_input[CONF_SECURITY_TOKEN],
                entry_auction(entry),
            )
            if not errors:
                return self.async_update_reload_and_abort(
                    entry,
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
            description_placeholders=TOKEN_HELP_PLACEHOLDERS,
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
                    title="European Electricity Prices",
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
            description_placeholders=TOKEN_HELP_PLACEHOLDERS,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        _config_entry: config_entries.ConfigEntry,
    ) -> ElectricityPricesOptionsFlow:
        """Allow changing the day-ahead auction."""
        return ElectricityPricesOptionsFlow()


class ElectricityPricesOptionsFlow(config_entries.OptionsFlowWithReload):
    """Change the day-ahead auction of an existing entry."""

    async def async_step_init(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Validate the selected auction before storing it."""
        errors = {}
        if user_input is not None:
            auction = Auction(user_input[CONF_AUCTION])
            retry = entry_retry_state(self.hass, self.config_entry)
            async with retry.lock:
                errors = await async_validate(
                    self.hass,
                    self.config_entry.data[CONF_SECURITY_TOKEN],
                    auction,
                    retry,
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
