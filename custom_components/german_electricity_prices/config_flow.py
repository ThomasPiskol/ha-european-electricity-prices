"""Config flow for German Electricity Prices."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_DATA_SOURCES,
    CONF_SECURITY_TOKEN,
    CONF_SOURCE_PRIORITY,
    CONF_SURCHARGES,
    DOMAIN,
)
from .data import entry_source_priority, entry_surcharges, store_prefetched
from .preview import async_setup_preview, form_errors
from .price_client import EntsoePriceClient
from .price_models import DE_LU, PriceSchedule
from .price_source import (
    SOURCE_PRIORITY,
    DataSource,
    PriceAuthenticationError,
    PriceCommunicationError,
    PriceInvalidDataError,
    PriceRateLimitError,
    PriceRequestError,
    PriceServerError,
    PriceSourceError,
)
from .tariff import (
    MAX_SURCHARGES,
    Surcharge,
    SurchargeError,
    SurchargeKind,
    entered_value,
    stored_value,
    surcharges_from_options,
    surcharges_to_options,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from homeassistant.core import HomeAssistant


TOKEN_HELP_PLACEHOLDERS = {"transparency_url": "https://transparency.entsoe.eu/"}


async def async_fetch_delivery_days(
    hass: HomeAssistant, token: str
) -> tuple[PriceSchedule, ...]:
    """Fetch today and tomorrow for DE-LU concurrently."""
    today = datetime.now(DE_LU.timezone).date()
    client = EntsoePriceClient(token, async_get_clientsession(hass))
    outcomes = await client.async_fetch_days(DE_LU, (today, today + timedelta(days=1)))
    schedules = []
    for outcome in outcomes.values():
        if isinstance(outcome, PriceSourceError):
            raise outcome
        schedules.append(outcome)
    return tuple(schedules)


async def async_validate(hass: HomeAssistant, token: str) -> dict[str, str]:
    """Return form errors of a test fetch, empty if the settings work."""
    try:
        schedules = await async_fetch_delivery_days(hass, token)
    except PriceAuthenticationError:
        reason = "auth"
    except PriceCommunicationError, PriceServerError:
        reason = "connection"
    except PriceRateLimitError:
        reason = "rate_limit"
    except PriceInvalidDataError:
        reason = "invalid_data"
    except PriceRequestError:
        reason = "unknown"
    else:
        store_prefetched(hass, DataSource.ENTSOE, schedules)
        return {}
    return {"base": reason}


class ElectricityPricesFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure German Electricity Prices."""

    VERSION = 1

    def __init__(self) -> None:
        """Remember the sources chosen in the first step."""
        self._source_priority: list[DataSource] = []

    async def async_step_reauth(
        self, _entry_data: dict
    ) -> config_entries.ConfigFlowResult:
        """Start reauthentication, which only an entry using ENTSO-E can need."""
        if DataSource.ENTSOE not in entry_source_priority(self._get_reauth_entry()):
            return self.async_abort(reason="reauth_not_applicable")
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Replace credentials and retain the stable market identity."""
        errors = {}
        if user_input is not None:
            entry = self._get_reauth_entry()
            errors = await async_validate(self.hass, user_input[CONF_SECURITY_TOKEN])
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
        """Choose the data sources; their source priority follows the default."""
        await self._async_claim_identity()
        errors = {}
        if user_input is not None:
            selected = set(user_input[CONF_DATA_SOURCES])
            self._source_priority = [
                source for source in SOURCE_PRIORITY if source in selected
            ]
            if not self._source_priority:
                errors[CONF_DATA_SOURCES] = "no_data_source"
            elif DataSource.ENTSOE in self._source_priority:
                return await self.async_step_token()
            else:
                return self._create_entry()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_DATA_SOURCES,
                        default=(user_input or {}).get(
                            CONF_DATA_SOURCES,
                            [source.value for source in SOURCE_PRIORITY],
                        ),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=[source.value for source in SOURCE_PRIORITY],
                            multiple=True,
                            mode=SelectSelectorMode.LIST,
                            translation_key="data_source",
                        )
                    ),
                },
            ),
            errors=errors,
        )

    async def async_step_token(
        self,
        user_input: dict | None = None,
    ) -> config_entries.ConfigFlowResult:
        """Ask for the ENTSO-E security token and check it with a live request."""
        errors = {}
        if user_input is not None:
            errors = await async_validate(self.hass, user_input[CONF_SECURITY_TOKEN])
            if not errors:
                return self._create_entry(user_input[CONF_SECURITY_TOKEN])

        return self.async_show_form(
            step_id="token",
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
            description_placeholders=TOKEN_HELP_PLACEHOLDERS,
        )

    async def _async_claim_identity(self) -> None:
        """Allow one entry per Home Assistant instance."""
        await self.async_set_unique_id(DE_LU.eic, raise_on_progress=False)
        self._abort_if_unique_id_configured()

    def _create_entry(
        self, token: str | None = None
    ) -> config_entries.ConfigFlowResult:
        data: dict[str, Any] = {
            CONF_SOURCE_PRIORITY: [source.value for source in self._source_priority]
        }
        if token is not None:
            data[CONF_SECURITY_TOKEN] = token
        return self.async_create_entry(title="German Electricity Prices", data=data)

    @staticmethod
    @callback
    def async_get_options_flow(
        _config_entry: config_entries.ConfigEntry,
    ) -> ElectricityPricesOptionsFlow:
        """Allow managing the surcharges."""
        return ElectricityPricesOptionsFlow()


class ElectricityPricesOptionsFlow(config_entries.OptionsFlowWithReload):
    """Manage the data sources and surcharges of an entry."""

    def __init__(self) -> None:
        """Remember which surcharge a form adds or edits, and pending changes."""
        self._kind = SurchargeKind.FIXED
        self._index: int | None = None
        self._removal_indexes: list[int] = []
        self._selection: list[DataSource] = []

    def _surcharges(self) -> tuple[Surcharge, ...]:
        """Return the stored surcharges; unusable stored options count as none."""
        try:
            return entry_surcharges(self.config_entry)
        except SurchargeError:
            return ()

    def _save(self, surcharges: Sequence[Surcharge]) -> config_entries.ConfigFlowResult:
        """Store the surcharges, keeping every other option, and reload."""
        return self.async_create_entry(
            data={
                **self.config_entry.options,
                CONF_SURCHARGES: surcharges_to_options(surcharges),
            }
        )

    async def async_step_init(
        self, _user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Offer the actions that make sense now."""
        menu = ["data_sources"]
        if len(entry_source_priority(self.config_entry)) > 1:
            menu.append("source_priority")
        menu.append("add_surcharge")
        if self._surcharges():
            menu += ["edit_surcharge", "remove_surcharge", "reorder_surcharges"]
        return self.async_show_menu(step_id="init", menu_options=menu)

    def _save_sources(
        self, sources: Sequence[DataSource], token: str | None = None
    ) -> config_entries.ConfigFlowResult:
        """
        Store the sources, most preferred first, and reload.

        The token is the credential of ENTSO-E: it is kept only while ENTSO-E
        is selected. The sources live in the entry's data, where the setup flow
        put them, so the reload is requested here: the options stay as they were.
        """
        data = {
            **self.config_entry.data,
            CONF_SOURCE_PRIORITY: [source.value for source in sources],
        }
        if DataSource.ENTSOE not in sources:
            data.pop(CONF_SECURITY_TOKEN, None)
        elif token is not None:
            data[CONF_SECURITY_TOKEN] = token
        if self.hass.config_entries.async_update_entry(self.config_entry, data=data):
            self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
        return self.async_create_entry(data=dict(self.config_entry.options))

    def _needs_token(self) -> bool:
        return DataSource.ENTSOE in self._selection and not self.config_entry.data.get(
            CONF_SECURITY_TOKEN
        )

    async def async_step_data_sources(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """
        Choose the data sources.

        Sources that stay keep their priority; added ones rank last.
        """
        current = entry_source_priority(self.config_entry)
        errors: dict[str, str] = {}
        if user_input is not None:
            chosen = set(user_input[CONF_DATA_SOURCES])
            if not chosen:
                errors[CONF_DATA_SOURCES] = "no_data_source"
            else:
                self._selection = [source for source in current if source in chosen]
                self._selection += [
                    source
                    for source in SOURCE_PRIORITY
                    if source in chosen and source not in current
                ]
                if any(source not in chosen for source in current):
                    return await self.async_step_confirm_remove_sources()
                return await self._async_save_or_ask_for_token()

        return self.async_show_form(
            step_id="data_sources",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_DATA_SOURCES,
                        default=(user_input or {}).get(
                            CONF_DATA_SOURCES, [source.value for source in current]
                        ),
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=[source.value for source in SOURCE_PRIORITY],
                            multiple=True,
                            mode=SelectSelectorMode.LIST,
                            translation_key="data_source",
                        )
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_confirm_remove_sources(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Remove the unselected sources once the operator confirms."""
        if user_input is not None:
            return await self._async_save_or_ask_for_token()
        removed = [
            source.display_name
            for source in entry_source_priority(self.config_entry)
            if source not in self._selection
        ]
        return self.async_show_form(
            step_id="confirm_remove_sources",
            data_schema=vol.Schema({}),
            description_placeholders={"sources": ", ".join(removed)},
        )

    async def _async_save_or_ask_for_token(
        self,
    ) -> config_entries.ConfigFlowResult:
        if self._needs_token():
            return await self.async_step_token()
        return self._save_sources(self._selection)

    async def async_step_token(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Ask for the token of a newly selected ENTSO-E and check it live."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await async_validate(self.hass, user_input[CONF_SECURITY_TOKEN])
            if not errors:
                return self._save_sources(
                    self._selection, user_input[CONF_SECURITY_TOKEN]
                )

        return self.async_show_form(
            step_id="token",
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
                }
            ),
            errors=errors,
            description_placeholders=TOKEN_HELP_PLACEHOLDERS,
        )

    async def async_step_source_priority(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Move one data source to a new position."""
        sources = list(entry_source_priority(self.config_entry))
        if user_input is not None:
            moved = DataSource(user_input["source"])
            sources.remove(moved)
            sources.insert(int(user_input["position"]) - 1, moved)
            return self._save_sources(sources)
        return self.async_show_form(
            step_id="source_priority",
            data_schema=vol.Schema(
                {
                    vol.Required("source"): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(
                                    value=source.value,
                                    label=f"{index + 1}. {source.display_name}",
                                )
                                for index, source in enumerate(sources)
                            ],
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Required("position", default=1): NumberSelector(
                        NumberSelectorConfig(
                            mode=NumberSelectorMode.BOX,
                            min=1,
                            max=len(sources),
                            step=1,
                        )
                    ),
                }
            ),
        )

    async def async_step_add_surcharge(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Ask which kind of surcharge to add, then show that kind's form."""
        if len(self._surcharges()) >= MAX_SURCHARGES:
            return self.async_abort(reason="too_many_surcharges")
        if user_input is None:
            return self.async_show_form(
                step_id="add_surcharge",
                data_schema=vol.Schema(
                    {
                        vol.Required("kind", default=SurchargeKind.FIXED): (
                            SelectSelector(
                                SelectSelectorConfig(
                                    options=[kind.value for kind in SurchargeKind],
                                    translation_key="surcharge_kind",
                                )
                            )
                        )
                    }
                ),
            )
        self._index = None
        return await self._async_step_for_kind(SurchargeKind(user_input["kind"]))

    async def async_step_edit_surcharge(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Pick the surcharge to edit; its kind stays as it is."""
        surcharges = self._surcharges()
        if user_input is None:
            return self.async_show_form(
                step_id="edit_surcharge",
                data_schema=vol.Schema(
                    {vol.Required("surcharge"): _surcharge_selector(surcharges)}
                ),
            )
        self._index = int(user_input["surcharge"])
        return await self._async_step_for_kind(surcharges[self._index].kind)

    async def _async_step_for_kind(
        self, kind: SurchargeKind
    ) -> config_entries.ConfigFlowResult:
        self._kind = kind
        if kind is SurchargeKind.FIXED:
            return await self.async_step_surcharge_fixed()
        if kind is SurchargeKind.PERCENT_OF_DAY_AHEAD:
            return await self.async_step_surcharge_percent_of_day_ahead()
        return await self.async_step_surcharge_percent_of_subtotal()

    async def async_step_surcharge_fixed(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Add or edit a fixed amount in ct/kWh."""
        return await self._async_surcharge_form("surcharge_fixed", user_input)

    async def async_step_surcharge_percent_of_day_ahead(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Add or edit a percentage of the day-ahead price."""
        return await self._async_surcharge_form(
            "surcharge_percent_of_day_ahead", user_input
        )

    async def async_step_surcharge_percent_of_subtotal(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Add or edit a percentage of the subtotal, such as VAT."""
        return await self._async_surcharge_form(
            "surcharge_percent_of_subtotal", user_input
        )

    async def _async_surcharge_form(
        self, step_id: str, user_input: dict | None
    ) -> config_entries.ConfigFlowResult:
        surcharges = self._surcharges()
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                return self._save(self.surcharges_with(user_input))
            except SurchargeError as error:
                errors = form_errors(error)
            current = user_input
        elif self._index is not None:
            current = _entered_values(surcharges[self._index])
        else:
            current = {}

        fields: dict[Any, Any] = {
            vol.Required("name", default=current.get("name", "")): TextSelector(),
            vol.Required("value", default=current.get("value", vol.UNDEFINED)): (
                NumberSelector(
                    NumberSelectorConfig(
                        mode=NumberSelectorMode.BOX,
                        step="any",
                        unit_of_measurement=(
                            "ct/kWh" if self._kind is SurchargeKind.FIXED else "%"
                        ),
                    )
                )
            ),
        }
        if self._kind is SurchargeKind.PERCENT_OF_DAY_AHEAD:
            fields[vol.Optional("absolute", default=current.get("absolute", False))] = (
                BooleanSelector()
            )
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema(fields),
            errors=errors,
            preview=DOMAIN,
        )

    @staticmethod
    async def async_setup_preview(hass: HomeAssistant) -> None:
        """Register the websocket command behind the forms' preview."""
        async_setup_preview(hass)

    def surcharges_with(self, user_input: dict) -> tuple[Surcharge, ...]:
        """
        Return the surcharges as they would be with this form input applied.

        The input replaces the surcharge being edited, or comes last when adding.
        Invalid input raises a `SurchargeError`.
        """
        options = surcharges_to_options(self._surcharges())
        new = {
            "name": user_input.get("name", ""),
            "kind": self._kind.value,
            "value": f"{stored_value(user_input['value']).normalize():f}",
            "absolute": bool(user_input.get("absolute", False)),
        }
        if self._index is None:
            options.append(new)
        else:
            # This form cannot edit scheduled values, so the surcharge keeps them.
            if "schedule" in options[self._index]:
                new["schedule"] = options[self._index]["schedule"]
            options[self._index] = new
        return surcharges_from_options(options)

    async def async_step_remove_surcharge(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Pick the surcharges to remove."""
        surcharges = self._surcharges()
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input["surcharges"]:
                self._removal_indexes = sorted(
                    int(index) for index in user_input["surcharges"]
                )
                return await self.async_step_confirm_remove()
            errors["surcharges"] = "nothing_selected"
        return self.async_show_form(
            step_id="remove_surcharge",
            data_schema=vol.Schema(
                {
                    vol.Required("surcharges", default=[]): _surcharge_selector(
                        surcharges, multiple=True
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_confirm_remove(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Remove the picked surcharges once the operator confirms."""
        surcharges = self._surcharges()
        if user_input is not None:
            return self._save(
                [
                    surcharge
                    for index, surcharge in enumerate(surcharges)
                    if index not in self._removal_indexes
                ]
            )
        names = ", ".join(surcharges[index].name for index in self._removal_indexes)
        return self.async_show_form(
            step_id="confirm_remove",
            data_schema=vol.Schema({}),
            description_placeholders={"names": names},
        )

    async def async_step_reorder_surcharges(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """Move one surcharge to a new position."""
        surcharges = list(self._surcharges())
        if user_input is not None:
            moved = surcharges.pop(int(user_input["surcharge"]))
            surcharges.insert(int(user_input["position"]) - 1, moved)
            return self._save(surcharges)
        return self.async_show_form(
            step_id="reorder_surcharges",
            data_schema=vol.Schema(
                {
                    vol.Required("surcharge"): _surcharge_selector(tuple(surcharges)),
                    vol.Required("position", default=1): NumberSelector(
                        NumberSelectorConfig(
                            mode=NumberSelectorMode.BOX,
                            min=1,
                            max=len(surcharges),
                            step=1,
                        )
                    ),
                }
            ),
        )


def _surcharge_selector(
    surcharges: Sequence[Surcharge], *, multiple: bool = False
) -> SelectSelector:
    """List surcharges by position and name; the value is the zero-based index."""
    return SelectSelector(
        SelectSelectorConfig(
            options=[
                SelectOptionDict(
                    value=str(index), label=f"{index + 1}. {surcharge.name}"
                )
                for index, surcharge in enumerate(surcharges)
            ],
            multiple=multiple,
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


def _entered_values(surcharge: Surcharge) -> dict[str, Any]:
    """Return a surcharge as the form shows it: ct/kWh or %."""
    return {
        "name": surcharge.name,
        "value": float(entered_value(surcharge.value)),
        "absolute": surcharge.absolute,
    }
