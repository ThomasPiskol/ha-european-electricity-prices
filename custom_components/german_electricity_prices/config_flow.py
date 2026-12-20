"""Config flow for German Electricity Prices."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    DateSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    ObjectSelector,
    ObjectSelectorConfig,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.translation import async_get_translations

from .const import (
    CONF_DATA_SOURCES,
    CONF_SECURITY_TOKEN,
    CONF_SOURCE_PRIORITY,
    CONF_SURCHARGES,
    DOMAIN,
)
from .data import entry_source_priority, entry_surcharges, store_prefetched
from .preview import async_setup_preview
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
    MAX_SCHEDULED_VALUES,
    MAX_SURCHARGES,
    Surcharge,
    SurchargeError,
    SurchargeKind,
    SurchargeProblem,
    check_kind_changes,
    entered_value,
    stored_value,
    surcharges_from_options,
    surcharges_to_options,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from decimal import Decimal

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
        """Remember the data sources chosen while the flow runs."""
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
        menu.append("surcharges")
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

    async def async_step_surcharges(
        self, user_input: dict | None = None
    ) -> config_entries.ConfigFlowResult:
        """
        Edit all surcharges in one list and store them with one Submit.

        Rows are edited in the frontend's dialogs, so a problem can only be shown
        for the whole list, and its message names the surcharge.
        """
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            try:
                return self._save(self.surcharges_with(user_input))
            except SurchargeError as error:
                errors = {CONF_SURCHARGES: _error_key(error)}
                placeholders = _error_placeholders(
                    error, user_input.get(CONF_SURCHARGES)
                )
        texts = await _async_row_texts(self.hass)
        stored = self._surcharges()
        default = (
            user_input[CONF_SURCHARGES]
            if user_input is not None
            else [_row(surcharge) for surcharge in stored]
        )
        return self.async_show_form(
            step_id="surcharges",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SURCHARGES, default=default): ObjectSelector(
                        _row_selector_config(texts)
                    )
                }
            ),
            errors=errors,
            description_placeholders={
                **placeholders,
                "surcharges": _summary(stored, texts),
                "max_surcharges": str(MAX_SURCHARGES),
                "max_scheduled_values": str(MAX_SCHEDULED_VALUES),
            },
            preview=DOMAIN,
        )

    @staticmethod
    async def async_setup_preview(hass: HomeAssistant) -> None:
        """Register the websocket command behind the form's preview."""
        async_setup_preview(hass)

    def surcharges_with(self, user_input: dict) -> tuple[Surcharge, ...]:
        """
        Return the surcharges of the form's list, entered in ct/kWh and %.

        Invalid input raises a `SurchargeError` with the position of the row.
        """
        rows = user_input.get(CONF_SURCHARGES) or []
        if not isinstance(rows, list):
            raise SurchargeError(SurchargeProblem.MALFORMED)
        surcharges = surcharges_from_options(
            [_option(index, row) for index, row in enumerate(rows)]
        )
        check_kind_changes(self._surcharges(), surcharges)
        return surcharges


def _option(index: int, row: object) -> dict[str, Any]:
    """Convert a form row to its stored option, converting entered values."""
    scheduled = row.get("schedule") or [] if isinstance(row, dict) else None
    if (
        not isinstance(row, dict)
        or not isinstance(scheduled, list)
        or not all(isinstance(item, dict) for item in scheduled)
    ):
        raise SurchargeError(SurchargeProblem.MALFORMED, index)
    option: dict[str, Any] = {
        "name": row.get("name", ""),
        "kind": row.get("kind"),
        "value": _stored_text(row.get("value")),
        "absolute": bool(row.get("absolute", False)),
    }
    if scheduled:
        option["schedule"] = [
            {
                "effective_date": item.get("effective_date"),
                "value": _stored_text(item.get("value")),
            }
            for item in scheduled
        ]
    return option


def _stored_text(entered: object) -> object:
    """
    Convert an entered number to its exact stored decimal text.

    Anything that is not a finite number is passed on, so that the validation
    of the stored options rejects it with the surcharge it belongs to.
    """
    try:
        return f"{stored_value(entered).normalize():f}"
    except SurchargeError:
        return entered


def _row(surcharge: Surcharge) -> dict[str, Any]:
    """Return a surcharge as a form row: ct/kWh or %."""
    row: dict[str, Any] = {
        "name": surcharge.name,
        "kind": surcharge.kind.value,
        "value": _entered_number(surcharge.value),
        "absolute": surcharge.absolute,
    }
    if surcharge.schedule:
        row["schedule"] = [
            {
                "effective_date": scheduled.effective_date.isoformat(),
                "value": _entered_number(scheduled.value),
            }
            for scheduled in surcharge.schedule
        ]
    return row


def _entered_number(stored: Decimal) -> float:
    return float(entered_value(stored))


def _entered_text(stored: Decimal) -> str:
    return f"{entered_value(stored).normalize():f}"


async def _async_row_texts(hass: HomeAssistant) -> dict[str, str]:
    """
    Return the labels of the list's rows and the summary's phrases.

    Frontends do not translate fields inside rows, so they are static strings in
    the system language: German, or English for every other language.
    """
    language = "de" if hass.config.language.split("-")[0].lower() == "de" else "en"
    texts: dict[str, str] = {}
    for category, prefix, name in (
        ("options", f"component.{DOMAIN}.options.step.surcharges.data.", "{}"),
        ("selector", f"component.{DOMAIN}.selector.surcharge_kind.options.", "kind_{}"),
    ):
        translations = await async_get_translations(hass, language, category, [DOMAIN])
        texts |= {
            name.format(key.removeprefix(prefix)): text
            for key, text in translations.items()
            if key.startswith(prefix)
        }
    return texts


def _row_selector_config(texts: dict[str, str]) -> ObjectSelectorConfig:
    """Describe a surcharge row, with its scheduled values nested inside."""
    return {
        "multiple": True,
        "label_field": "name",
        "fields": {
            "name": {
                "selector": TextSelector(),
                "required": True,
                "label": texts.get("row_name", "Name"),
            },
            "kind": {
                "selector": SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(
                                value=kind.value,
                                label=texts.get(f"kind_{kind.value}", kind.value),
                            )
                            for kind in SurchargeKind
                        ],
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                "required": True,
                "default": SurchargeKind.FIXED.value,
                "label": texts.get("row_kind", "Kind"),
            },
            "value": {
                "selector": _value_selector(),
                "required": True,
                "label": texts.get("row_value", "Value"),
            },
            "absolute": {
                "selector": BooleanSelector(),
                "default": False,
                "label": texts.get("row_absolute", "Absolute"),
            },
            "schedule": {
                "selector": ObjectSelector(
                    {
                        "multiple": True,
                        "label_field": "effective_date",
                        "description_field": "value",
                        "fields": {
                            "effective_date": {
                                "selector": DateSelector(),
                                "required": True,
                                "label": texts.get(
                                    "row_effective_date", "Effective date"
                                ),
                            },
                            "value": {
                                "selector": _value_selector(),
                                "required": True,
                                "label": texts.get("row_value", "Value"),
                            },
                        },
                    }
                ),
                "label": texts.get("row_schedule", "Scheduled values"),
            },
        },
    }


def _value_selector() -> NumberSelector:
    return NumberSelector(NumberSelectorConfig(mode=NumberSelectorMode.BOX, step="any"))


def _summary(surcharges: Sequence[Surcharge], texts: dict[str, str]) -> str:
    """List every surcharge with its kind, value and value timeline."""
    if not surcharges:
        return texts.get("summary_none", "No surcharges.")
    lines = []
    for position, surcharge in enumerate(surcharges, start=1):
        line = texts.get(
            f"summary_{surcharge.kind.value}", "{position}. {name}: {value}"
        ).format(
            position=position,
            name=_escape_markdown(surcharge.name),
            value=_entered_text(surcharge.value),
        )
        lines.append(
            " ".join(
                [
                    line,
                    *(
                        texts.get("summary_from", "→ from {date}: {value}").format(
                            date=scheduled.effective_date.isoformat(),
                            value=_entered_text(scheduled.value),
                        )
                        for scheduled in surcharge.schedule
                    ),
                ]
            )
        )
    return "\n".join(lines)


def _escape_markdown(text: str) -> str:
    """Show a name literally in a Markdown description."""
    return re.sub(r"([\\`*_{}\[\]<>#|~])", r"\\\1", text)


_ERROR_KEYS = {
    SurchargeProblem.EMPTY_NAME: "empty_name",
    SurchargeProblem.DUPLICATE_NAME: "duplicate_name",
    SurchargeProblem.INVALID_VALUE: "invalid_value",
    SurchargeProblem.PERCENTAGE_OUT_OF_RANGE: "percentage_out_of_range",
    SurchargeProblem.TOO_MANY: "too_many_surcharges",
    SurchargeProblem.MALFORMED: "malformed",
    SurchargeProblem.TOO_MANY_SCHEDULED_VALUES: "too_many_scheduled_values",
    SurchargeProblem.DUPLICATE_EFFECTIVE_DATE: "duplicate_effective_date",
    SurchargeProblem.INVALID_EFFECTIVE_DATE: "invalid_effective_date",
    SurchargeProblem.KIND_CHANGED_WITH_SCHEDULE: "kind_changed_with_schedule",
}
_SCHEDULED_ERROR_KEYS = {
    SurchargeProblem.INVALID_VALUE: "invalid_scheduled_value",
    SurchargeProblem.PERCENTAGE_OUT_OF_RANGE: "scheduled_percentage_out_of_range",
}


def _error_key(error: SurchargeError) -> str:
    """Name the translated message; scheduled values have their own wording."""
    if error.effective_date is not None and error.problem in _SCHEDULED_ERROR_KEYS:
        return _SCHEDULED_ERROR_KEYS[error.problem]
    return _ERROR_KEYS[error.problem]


def _error_placeholders(error: SurchargeError, rows: object) -> dict[str, str]:
    """Name the surcharge, and the date where the problem has one."""
    position = "" if error.index is None else str(error.index + 1)
    name = ""
    if error.index is not None and isinstance(rows, list) and error.index < len(rows):
        row = rows[error.index]
        name = str(row.get("name", "")).strip() if isinstance(row, dict) else ""
    return {
        "name": name or f"#{position}",
        "position": position,
        "date": ""
        if error.effective_date is None
        else error.effective_date.isoformat(),
    }
