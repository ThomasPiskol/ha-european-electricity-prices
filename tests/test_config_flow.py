"""Verify German Electricity Prices configuration through the flow seam."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

if TYPE_CHECKING:
    from collections.abc import Generator

    from homeassistant.core import HomeAssistant
    from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.german_electricity_prices.const import (
    CONF_DATA_SOURCES,
    CONF_SECURITY_TOKEN,
    CONF_SOURCE_PRIORITY,
    DOMAIN,
)
from custom_components.german_electricity_prices.price_models import (
    DE_LU,
    PriceSchedule,
    ScheduleStatus,
)
from custom_components.german_electricity_prices.price_source import (
    DataSource,
    PriceAuthenticationError,
    PriceCommunicationError,
    PriceInvalidDataError,
    PriceRateLimitError,
    PriceRequestError,
    PriceServerError,
)

from .conftest import TODAY, TOMORROW, FakeUpstream, day_schedule, setup_entry

CURRENT = "sensor.german_electricity_prices_current_price"
PACKAGE = "custom_components.german_electricity_prices"
FETCH = f"{PACKAGE}.config_flow.async_fetch_delivery_days"
SETUP_ENTRY = f"{PACKAGE}.async_setup_entry"

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


def test_domain_is_the_published_identity() -> None:
    """Storage keys, entity IDs and the action all derive from this value."""
    manifest = (
        Path(__file__).parent.parent / PACKAGE.replace(".", "/") / "manifest.json"
    )

    assert DOMAIN == "german_electricity_prices"
    assert json.loads(manifest.read_text(encoding="utf-8"))["domain"] == DOMAIN


async def start_user_flow(hass: HomeAssistant) -> dict[str, Any]:
    """Open the setup form."""
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def select_sources(
    hass: HomeAssistant, result: dict[str, Any], *sources: str
) -> dict[str, Any]:
    """Submit the data source choice of the setup form."""
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_DATA_SOURCES: list(sources)}
    )


async def open_token_form(hass: HomeAssistant, source: str) -> dict[str, Any]:
    """Open the token form of setup (all sources) or of reauth (ENTSO-E entry)."""
    if source == config_entries.SOURCE_REAUTH:
        entry = MockConfigEntry(
            domain=DOMAIN,
            unique_id=DE_LU.eic,
            data={CONF_SECURITY_TOKEN: "synthetic-secret"},
        )
        entry.add_to_hass(hass)
        return await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": source, "entry_id": entry.entry_id}
        )
    result = await start_user_flow(hass)
    return await select_sources(hass, result, "entsoe", "smard", "energy_charts")


@pytest.mark.parametrize(
    "source", [config_entries.SOURCE_USER, config_entries.SOURCE_REAUTH]
)
async def test_server_error_keeps_token_form_open(
    hass: HomeAssistant, source: str
) -> None:
    """Server errors allow retrying setup or replacement credentials."""
    result = await open_token_form(hass, source)
    with patch(
        FETCH,
        side_effect=PriceServerError("unavailable"),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_SECURITY_TOKEN: "replacement"}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "connection"}


@pytest.mark.parametrize(
    "source", [config_entries.SOURCE_USER, config_entries.SOURCE_REAUTH]
)
async def test_token_forms_link_to_the_transparency_platform(
    hass: HomeAssistant, source: str
) -> None:
    """Token forms tell operators where to obtain ENTSO-E API access."""
    result = await open_token_form(hass, source)
    assert result["type"] is FlowResultType.FORM
    assert result["description_placeholders"]["transparency_url"] == (
        "https://transparency.entsoe.eu/"
    )


async def test_setup_reuses_the_prices_the_flow_verified(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """Validation is the only ENTSO-E request; setup adopts its result."""
    upstream = sources[DataSource.ENTSOE]
    result = await open_token_form(hass, config_entries.SOURCE_USER)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SECURITY_TOKEN: "synthetic-secret"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert sorted(upstream.calls) == [TODAY, TOMORROW]
    status = hass.states.get("sensor.german_electricity_prices_entso_e_refresh_status")
    assert status.state == "ok"
    price = hass.states.get("sensor.german_electricity_prices_current_price")
    assert price.state != "unavailable"
    entry_id = result["result"].entry_id
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, entry_id), entry_id
    )
    assert device is not None
    assert device.name == "German Electricity Prices"


async def test_valid_no_data_creates_one_de_lu_entry(hass: HomeAssistant) -> None:
    """Valid no-data is a usable flow result, not an authentication failure."""
    result = await open_token_form(hass, config_entries.SOURCE_USER)

    start = datetime(2026, 12, 6, 23, tzinfo=UTC)
    end = datetime(2026, 12, 7, 23, tzinfo=UTC)
    schedule = PriceSchedule(
        DE_LU,
        start.astimezone(DE_LU.timezone).date(),
        start,
        end,
        None,
        ScheduleStatus.NO_DATA,
        (),
    )

    with (
        patch(FETCH, return_value=(schedule,)),
        patch(SETUP_ENTRY, return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_SECURITY_TOKEN: "synthetic-secret"},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "German Electricity Prices"
    assert result["result"].domain == DOMAIN
    assert result["data"] == {
        CONF_SECURITY_TOKEN: "synthetic-secret",
        CONF_SOURCE_PRIORITY: ["entsoe", "smard", "energy_charts"],
    }
    assert result["options"] == {}


async def test_setup_offers_every_data_source_preselected(
    hass: HomeAssistant,
) -> None:
    """The first step asks for the data sources only, all of them preselected."""
    result = await start_user_flow(hass)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert [str(key) for key in result["data_schema"].schema] == [CONF_DATA_SOURCES]
    assert defaults_of(result) == {
        CONF_DATA_SOURCES: ["entsoe", "smard", "energy_charts"]
    }
    selector = next(iter(result["data_schema"].schema.values()))
    assert selector.config["options"] == ["entsoe", "smard", "energy_charts"]
    assert selector.config["multiple"] is True


async def test_only_smard_needs_no_token_and_asks_nothing(
    hass: HomeAssistant,
) -> None:
    """Without ENTSO-E there is no token step and no request during setup."""
    result = await start_user_flow(hass)

    with (
        patch(FETCH, new_callable=AsyncMock) as fetch,
        patch(SETUP_ENTRY, return_value=True),
    ):
        result = await select_sources(hass, result, "smard")

    fetch.assert_not_awaited()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "German Electricity Prices"
    assert result["data"] == {CONF_SOURCE_PRIORITY: ["smard"]}
    assert result["options"] == {}
    assert result["result"].unique_id == DE_LU.eic


async def test_all_three_sources_ask_for_a_token_and_validate_it(
    hass: HomeAssistant,
) -> None:
    """ENTSO-E needs the token step; the stored priority is the default order."""
    result = await start_user_flow(hass)

    result = await select_sources(hass, result, "energy_charts", "smard", "entsoe")

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "token"
    assert [str(key) for key in result["data_schema"].schema] == [CONF_SECURITY_TOKEN]
    fetch = AsyncMock(return_value=())
    with patch(FETCH, fetch), patch(SETUP_ENTRY, return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_SECURITY_TOKEN: "synthetic-secret"}
        )

    fetch.assert_awaited_once_with(hass, "synthetic-secret")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_SECURITY_TOKEN: "synthetic-secret",
        CONF_SOURCE_PRIORITY: ["entsoe", "smard", "energy_charts"],
    }
    assert result["options"] == {}


async def test_priority_keeps_the_default_order_of_the_selected_sources(
    hass: HomeAssistant,
) -> None:
    """Dropping ENTSO-E leaves SMARD before Energy-Charts, however submitted."""
    result = await start_user_flow(hass)

    with patch(SETUP_ENTRY, return_value=True):
        result = await select_sources(hass, result, "energy_charts", "smard")

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_SOURCE_PRIORITY: ["smard", "energy_charts"]}


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (PriceAuthenticationError("rejected"), "auth"),
        (PriceCommunicationError("offline"), "connection"),
        (PriceRateLimitError(600), "rate_limit"),
        (PriceInvalidDataError("garbage"), "invalid_data"),
        (PriceRequestError("refused"), "unknown"),
    ],
)
async def test_an_invalid_token_shows_the_error_and_allows_a_retry(
    hass: HomeAssistant, error: Exception, reason: str
) -> None:
    """A token that fails validation keeps the token step open."""
    result = await start_user_flow(hass)
    result = await select_sources(hass, result, "entsoe", "smard")

    with patch(FETCH, side_effect=error):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_SECURITY_TOKEN: "wrong"}
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "token"
    assert result["errors"] == {"base": reason}
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_no_source_selected_shows_an_error_on_the_field(
    hass: HomeAssistant,
) -> None:
    """At least one data source must be selected."""
    result = await start_user_flow(hass)

    result = await select_sources(hass, result)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {CONF_DATA_SOURCES: "no_data_source"}
    assert hass.config_entries.async_entries(DOMAIN) == []


@pytest.mark.usefixtures("entry")
async def test_a_second_entry_is_refused_before_asking_anything(
    hass: HomeAssistant,
) -> None:
    """One entry per instance: the setup flow aborts at once."""
    result = await start_user_flow(hass)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def open_options_step(
    hass: HomeAssistant, entry: MockConfigEntry, step: str
) -> dict[str, Any]:
    """Open the options menu and choose one of its entries."""
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": step}
    )


NETWORK = {"name": "Network", "kind": "fixed", "value": "0.12", "absolute": False}
MARGIN = {
    "name": "Margin",
    "kind": "percent_of_day_ahead",
    "value": "0.03",
    "absolute": True,
}
VAT = {
    "name": "VAT",
    "kind": "percent_of_subtotal",
    "value": "0.19",
    "absolute": False,
}
KINDS = ("fixed", "percent_of_day_ahead", "percent_of_subtotal")


def surcharge_entry(
    hass: HomeAssistant, *surcharges: dict[str, Any], **options: Any
) -> MockConfigEntry:
    """Add an entry whose options hold the given surcharges."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DE_LU.eic,
        data={CONF_SECURITY_TOKEN: "synthetic-secret"},
        options={"surcharges": list(surcharges), **options},
    )
    entry.add_to_hass(hass)
    return entry


async def configure(
    hass: HomeAssistant, result: dict[str, Any], user_input: dict[str, Any]
) -> dict[str, Any]:
    """Submit a form of the options flow."""
    return await hass.config_entries.options.async_configure(
        result["flow_id"], user_input
    )


def defaults_of(result: dict[str, Any]) -> dict[str, Any]:
    """Return the pre-filled values of a form."""
    return {
        str(key): key.default()
        for key in result["data_schema"].schema
        if key.default is not vol.UNDEFINED
    }


@pytest.fixture
def no_requests() -> Generator[AsyncMock]:
    """Fail the test if the flow or the reload asks ENTSO-E anything."""
    with (
        patch(FETCH, new_callable=AsyncMock) as fetch,
        patch(SETUP_ENTRY, return_value=True),
    ):
        yield fetch
        fetch.assert_not_awaited()


NETWORK_ROW = {"name": "Network", "kind": "fixed", "value": 12.0, "absolute": False}
MARGIN_ROW = {
    "name": "Margin",
    "kind": "percent_of_day_ahead",
    "value": 3.0,
    "absolute": True,
}
VAT_ROW = {
    "name": "VAT",
    "kind": "percent_of_subtotal",
    "value": 19.0,
    "absolute": False,
}
STROMSTEUER = {
    "name": "Stromsteuer",
    "kind": "fixed",
    "value": "0.0205",
    "absolute": False,
}
STROMSTEUER_ROW = {
    "name": "Stromsteuer",
    "kind": "fixed",
    "value": 2.05,
    "absolute": False,
}


def surcharge_form(result: dict[str, Any]) -> dict[str, Any]:
    """Return the list field's selector configuration of the Surcharges form."""
    [selector] = result["data_schema"].schema.values()
    return selector.config


def row_labels(result: dict[str, Any]) -> dict[str, str]:
    """Return the labels a surcharge row dialog shows."""
    fields = surcharge_form(result)["fields"]
    return {name: field["label"] for name, field in fields.items()}


async def test_menu_without_surcharges_offers_data_sources_and_surcharges(
    hass: HomeAssistant,
) -> None:
    """One source needs no priority, and surcharges are one entry."""
    entry = surcharge_entry(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["data_sources", "surcharges"]


async def test_menu_is_the_same_with_surcharges(hass: HomeAssistant) -> None:
    """There are no separate add, edit, remove or reorder entries."""
    entry = surcharge_entry(hass, NETWORK)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["menu_options"] == ["data_sources", "surcharges"]


async def test_form_lists_the_stored_surcharges_in_entered_units(
    hass: HomeAssistant,
) -> None:
    """Values show in ct/kWh or %, scheduled values in date order."""
    network = {
        **NETWORK,
        "value": "0.0985",
        "schedule": [
            {"effective_date": "2027-01-01", "value": "0.0912"},
            {"effective_date": "2027-07-01", "value": "0.094"},
        ],
    }
    entry = surcharge_entry(hass, network, MARGIN, VAT)

    result = await open_options_step(hass, entry, "surcharges")

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "surcharges"
    assert defaults_of(result) == {
        "surcharges": [
            {
                "name": "Network",
                "kind": "fixed",
                "value": 9.85,
                "absolute": False,
                "schedule": [
                    {"effective_date": "2027-01-01", "value": 9.12},
                    {"effective_date": "2027-07-01", "value": 9.4},
                ],
            },
            {**MARGIN_ROW},
            {**VAT_ROW},
        ]
    }
    assert result["preview"] == DOMAIN


async def test_form_is_one_list_with_a_row_dialog_and_nested_scheduled_values(
    hass: HomeAssistant,
) -> None:
    """One object-selector list labelled by name; the schedule nests inside."""
    entry = surcharge_entry(hass, NETWORK)

    result = await open_options_step(hass, entry, "surcharges")

    form = surcharge_form(result)
    assert list(result["data_schema"].schema) == ["surcharges"]
    assert form["multiple"] is True
    assert form["label_field"] == "name"
    assert "description_field" not in form
    assert list(form["fields"]) == ["name", "kind", "value", "absolute", "schedule"]
    assert [f.get("required") for f in form["fields"].values()] == [
        True,
        True,
        True,
        None,
        None,
    ]
    kinds = form["fields"]["kind"]["selector"].config["options"]
    assert [kind["value"] for kind in kinds] == list(KINDS)
    schedule = form["fields"]["schedule"]["selector"].config
    assert schedule["multiple"] is True
    assert list(schedule["fields"]) == ["effective_date", "value"]
    assert schedule["label_field"] == "effective_date"
    assert schedule["description_field"] == "value"


@pytest.mark.parametrize(
    ("language", "labels", "kind_label"),
    [
        (
            "en",
            {
                "name": "Name",
                "kind": "Kind",
                "value": "Value (ct/kWh for a fixed amount, % for a percentage)",
                "absolute": (
                    "Use the absolute day-ahead price (only for % of day-ahead price)"
                ),
                "schedule": "Scheduled values",
            },
            "Fixed amount (ct/kWh)",
        ),
        (
            "de",
            {
                "name": "Name",
                "kind": "Art",
                "value": "Wert (ct/kWh bei festem Betrag, % bei Prozentsatz)",
                "absolute": (
                    "Absoluten Day-Ahead-Preis verwenden"
                    " (nur für % des Day-Ahead-Preises)"
                ),
                "schedule": "Geplante Werte",
            },
            "Fester Betrag (ct/kWh)",
        ),
        (
            "fr",
            {
                "name": "Name",
                "kind": "Kind",
                "value": "Value (ct/kWh for a fixed amount, % for a percentage)",
                "absolute": (
                    "Use the absolute day-ahead price (only for % of day-ahead price)"
                ),
                "schedule": "Scheduled values",
            },
            "Fixed amount (ct/kWh)",
        ),
    ],
)
async def test_row_labels_follow_the_system_language_and_fall_back_to_english(
    hass: HomeAssistant, language: str, labels: dict[str, str], kind_label: str
) -> None:
    """Frontends do not translate fields inside rows, so the flow does."""
    hass.config.language = language
    entry = surcharge_entry(hass, NETWORK)

    result = await open_options_step(hass, entry, "surcharges")

    assert row_labels(result) == labels
    form = surcharge_form(result)
    kinds = form["fields"]["kind"]["selector"].config["options"]
    assert kinds[0]["label"] == kind_label
    nested = form["fields"]["schedule"]["selector"].config["fields"]
    assert nested["value"]["label"] == labels["value"]
    assert nested["effective_date"]["label"] == (
        "Gültig ab" if language == "de" else "Effective date"
    )


async def test_description_lists_every_surcharge_with_its_value_timeline(
    hass: HomeAssistant,
) -> None:
    """Kind, value in entered units and every scheduled value, in order."""
    network = {
        "name": "Network charges",
        "kind": "fixed",
        "value": "0.0985",
        "absolute": False,
        "schedule": [
            {"effective_date": "2027-07-01", "value": "0.094"},
            {"effective_date": "2027-01-01", "value": "0.0912"},
        ],
    }
    margin = {**MARGIN, "name": "Levy_*1"}
    entry = surcharge_entry(hass, network, margin, VAT)

    result = await open_options_step(hass, entry, "surcharges")

    assert result["description_placeholders"]["surcharges"] == (
        "1. Network charges, fixed amount: 9.85 ct/kWh"
        " → from 2027-01-01: 9.12 → from 2027-07-01: 9.4\n"
        "2. Levy\\_\\*1, % of day-ahead price: 3 %\n"
        "3. VAT, % of subtotal: 19 %"
    )


async def test_description_says_so_without_surcharges(hass: HomeAssistant) -> None:
    """An empty list is described, in German too."""
    hass.config.language = "de"
    entry = surcharge_entry(hass)

    result = await open_options_step(hass, entry, "surcharges")

    assert result["description_placeholders"]["surcharges"] == "Noch keine Aufschläge."
    assert defaults_of(result) == {"surcharges": []}


async def test_submit_stores_entered_values_sorted_and_keeps_other_options(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """9.85 ct becomes 0.0985, 3 % becomes 0.03, and the schedule is sorted."""
    entry = surcharge_entry(hass, NETWORK, other="kept")
    result = await open_options_step(hass, entry, "surcharges")

    result = await configure(
        hass,
        result,
        {
            "surcharges": [
                {
                    "name": "Network",
                    "kind": "fixed",
                    "value": 9.85,
                    "schedule": [
                        {"effective_date": "2027-07-01", "value": 9.4},
                        {"effective_date": "2027-01-01", "value": 9.12},
                    ],
                },
                {**MARGIN_ROW},
                {"name": "Fee", "kind": "fixed", "value": -2.5, "absolute": True},
                {**VAT_ROW, "absolute": True},
            ]
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        "other": "kept",
        "surcharges": [
            {
                "name": "Network",
                "kind": "fixed",
                "value": "0.0985",
                "absolute": False,
                "schedule": [
                    {"effective_date": "2027-01-01", "value": "0.0912"},
                    {"effective_date": "2027-07-01", "value": "0.094"},
                ],
            },
            MARGIN | {"value": "0.03"},
            {"name": "Fee", "kind": "fixed", "value": "-0.025", "absolute": False},
            VAT,
        ],
    }


async def test_rows_keep_their_order_when_reordered(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """The submitted order is the stored order, which is the calculation order."""
    entry = surcharge_entry(hass, NETWORK, MARGIN, VAT)
    result = await open_options_step(hass, entry, "surcharges")

    await configure(hass, result, {"surcharges": [VAT_ROW, NETWORK_ROW, MARGIN_ROW]})

    assert [item["name"] for item in entry.options["surcharges"]] == [
        "VAT",
        "Network",
        "Margin",
    ]


async def test_submitting_an_empty_list_removes_every_surcharge(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """No confirmation is asked; the options hold an empty list."""
    entry = surcharge_entry(hass, NETWORK, VAT)
    result = await open_options_step(hass, entry, "surcharges")

    result = await configure(hass, result, {"surcharges": []})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"surcharges": []}


async def test_submitting_the_stored_list_unchanged_stores_it_unchanged(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """Options of the earlier format survive a round trip through the form."""
    stored = [NETWORK, MARGIN, STROMSTEUER, VAT]
    entry = surcharge_entry(hass, *stored)
    result = await open_options_step(hass, entry, "surcharges")

    await configure(hass, result, {"surcharges": defaults_of(result)["surcharges"]})

    assert entry.options == {"surcharges": stored}


async def test_a_past_effective_date_is_stored_like_any_other(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """Today's and earlier dates are accepted and kept."""
    entry = surcharge_entry(hass)
    result = await open_options_step(hass, entry, "surcharges")

    await configure(
        hass,
        result,
        {
            "surcharges": [
                {
                    **NETWORK_ROW,
                    "schedule": [
                        {"effective_date": "2020-01-01", "value": 10},
                        {"effective_date": "2026-12-07", "value": 11},
                    ],
                }
            ]
        },
    )

    assert entry.options["surcharges"][0]["schedule"] == [
        {"effective_date": "2020-01-01", "value": "0.1"},
        {"effective_date": "2026-12-07", "value": "0.11"},
    ]


@pytest.mark.parametrize(
    ("rows", "key", "name", "position"),
    [
        (
            [NETWORK_ROW, {"name": "", "kind": "fixed", "value": 1}],
            "empty_name",
            "#2",
            "2",
        ),
        (
            [NETWORK_ROW, {**NETWORK_ROW, "name": "network"}],
            "duplicate_name",
            "network",
            "2",
        ),
        (
            [{**NETWORK_ROW, "value": float("nan")}],
            "invalid_value",
            "Network",
            "1",
        ),
        (
            [NETWORK_ROW, {**VAT_ROW, "value": 1001.0}],
            "percentage_out_of_range",
            "VAT",
            "2",
        ),
        (
            [{**VAT_ROW, "value": -100.5}],
            "percentage_out_of_range",
            "VAT",
            "1",
        ),
        (
            [{**NETWORK_ROW, "name": f"Fee {number}"} for number in range(21)],
            "too_many_surcharges",
            "#",
            "",
        ),
    ],
)
async def test_an_invalid_list_is_an_error_on_the_list_that_names_the_surcharge(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
    rows: list[dict[str, Any]],
    key: str,
    name: str,
    position: str,
) -> None:
    """Nothing is saved, and the submitted list stays in the form."""
    entry = surcharge_entry(hass, NETWORK)
    result = await open_options_step(hass, entry, "surcharges")

    result = await configure(hass, result, {"surcharges": rows})

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"surcharges": key}
    placeholders = result["description_placeholders"]
    assert (placeholders["name"], placeholders["position"]) == (name, position)
    assert defaults_of(result) == {"surcharges": rows}
    assert entry.options == {"surcharges": [NETWORK]}


async def test_a_row_that_is_not_an_object_is_a_form_error(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """A caller of the flow API that skips the frontend still gets an error."""
    entry = surcharge_entry(hass, NETWORK)
    result = await open_options_step(hass, entry, "surcharges")
    flow = hass.config_entries.options._progress[result["flow_id"]]  # noqa: SLF001

    result = await flow.async_step_surcharges({"surcharges": ["not a row"]})

    assert result["errors"] == {"surcharges": "malformed"}
    assert result["description_placeholders"]["name"] == "#1"
    assert entry.options == {"surcharges": [NETWORK]}


async def test_every_error_has_a_message_that_takes_the_placeholders(
    hass: HomeAssistant,
) -> None:
    """The message names the surcharge: placeholders fill it without leftovers."""
    english = json.loads(
        (Path(__file__).parent.parent / PACKAGE.replace(".", "/") / "translations")
        .joinpath("en.json")
        .read_text(encoding="utf-8")
    )["options"]["error"]
    entry = surcharge_entry(hass)
    result = await open_options_step(hass, entry, "surcharges")
    result = await configure(
        hass,
        result,
        {"surcharges": [NETWORK_ROW, {**NETWORK_ROW, "name": "network"}]},
    )

    message = english[result["errors"]["surcharges"]].format(
        **result["description_placeholders"]
    )

    assert message == "network: another surcharge already has this name."


def english_message(result: dict[str, Any]) -> str:
    """Fill the English message of a form's error with its placeholders."""
    english = json.loads(
        (Path(__file__).parent.parent / PACKAGE.replace(".", "/") / "translations")
        .joinpath("en.json")
        .read_text(encoding="utf-8")
    )["options"]["error"]
    return english[result["errors"]["surcharges"]].format(
        **result["description_placeholders"]
    )


def scheduled(row: dict[str, Any], *values: tuple[str, Any]) -> dict[str, Any]:
    """Return the row with scheduled values (effective date, value)."""
    return {
        **row,
        "schedule": [{"effective_date": day, "value": value} for day, value in values],
    }


VAT_SCHEDULED_RANGE = (
    "VAT: the scheduled value from 2027-01-01 must be between -100 % and 1000 %."
)


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        (
            [
                scheduled(
                    NETWORK_ROW,
                    ("2027-01-01", 10),
                    ("2027-07-01", 11),
                    ("2027-01-01", 12),
                )
            ],
            "Network: two scheduled values have the effective date 2027-01-01.",
        ),
        (
            [
                NETWORK_ROW,
                scheduled(
                    {**NETWORK_ROW, "name": "Levies"},
                    *((f"2027-01-{day:02d}", 1) for day in range(1, 12)),
                ),
            ],
            "Levies: there can be at most 10 scheduled values.",
        ),
        (
            [scheduled(NETWORK_ROW, ("2027-01-01", 10), ("2027-02-01", float("inf")))],
            "Network: enter a finite number as the scheduled value from 2027-02-01.",
        ),
        (
            [scheduled(VAT_ROW, ("2027-01-01", 1000.5))],
            VAT_SCHEDULED_RANGE,
        ),
        (
            [scheduled(VAT_ROW, ("2027-01-01", -101))],
            VAT_SCHEDULED_RANGE,
        ),
    ],
)
async def test_each_scheduled_value_problem_is_worded_with_the_surcharge(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
    rows: list[dict[str, Any]],
    message: str,
) -> None:
    """Nothing is saved, the list stays, and the message names the surcharge."""
    entry = surcharge_entry(hass, NETWORK)
    result = await open_options_step(hass, entry, "surcharges")

    result = await configure(hass, result, {"surcharges": rows})

    assert result["type"] is FlowResultType.FORM
    assert english_message(result) == message
    assert defaults_of(result) == {"surcharges": rows}
    assert entry.options == {"surcharges": [NETWORK]}


async def test_ten_scheduled_values_are_accepted(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """The limit is more than ten."""
    entry = surcharge_entry(hass)
    result = await open_options_step(hass, entry, "surcharges")
    row = scheduled(NETWORK_ROW, *((f"2027-01-{day:02d}", day) for day in range(1, 11)))

    result = await configure(hass, result, {"surcharges": [row]})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(entry.options["surcharges"][0]["schedule"]) == 10


KIND_CHANGE = (
    "Network: the kind cannot change while it has scheduled values. Remove them first."
)


@pytest.mark.parametrize(
    "rows",
    [
        # The kind changes while the surcharge has scheduled values.
        [scheduled({**VAT_ROW, "name": "Network"}, ("2027-01-01", 7))],
        # The name matches ignoring case.
        [scheduled({**VAT_ROW, "name": "NETWORK"}, ("2027-01-01", 7))],
        # Deleting and recreating it in one Submit is a kind change as well.
        [
            VAT_ROW,
            scheduled({**VAT_ROW, "name": "network"}, ("2027-01-01", 7)),
        ],
    ],
)
async def test_the_kind_cannot_change_while_the_surcharge_has_scheduled_values(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
    rows: list[dict[str, Any]],
) -> None:
    """Its values would silently change meaning between ct/kWh and %."""
    stored = {**NETWORK, "schedule": [{"effective_date": "2027-01-01", "value": "0.1"}]}
    entry = surcharge_entry(hass, stored)
    result = await open_options_step(hass, entry, "surcharges")

    result = await configure(hass, result, {"surcharges": rows})

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"surcharges": "kind_changed_with_schedule"}
    assert english_message(result).endswith(
        "the kind cannot change while it has scheduled values. Remove them first."
    )
    assert result["description_placeholders"]["name"] == rows[-1]["name"]
    assert defaults_of(result) == {"surcharges": rows}
    assert entry.options == {"surcharges": [stored]}


async def test_the_kind_change_message_names_the_surcharge(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """The text a person reads, in full."""
    entry = surcharge_entry(hass, NETWORK)
    result = await open_options_step(hass, entry, "surcharges")

    result = await configure(
        hass,
        result,
        {"surcharges": [scheduled({**VAT_ROW, "name": "Network"}, ("2027-01-01", 7))]},
    )

    assert english_message(result) == KIND_CHANGE


async def test_the_kind_changes_without_scheduled_values_and_a_renamed_surcharge_is_new(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """Only a surcharge that keeps its name and has scheduled values is held back."""
    entry = surcharge_entry(hass, NETWORK, MARGIN)
    result = await open_options_step(hass, entry, "surcharges")
    renamed = scheduled({**VAT_ROW, "name": "Mehrwertsteuer"}, ("2027-01-01", 7))

    result = await configure(
        hass,
        result,
        {"surcharges": [{**VAT_ROW, "name": "Network"}, renamed]},
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert [(item["name"], item["kind"]) for item in entry.options["surcharges"]] == [
        ("Network", "percent_of_subtotal"),
        ("Mehrwertsteuer", "percent_of_subtotal"),
    ]


async def test_a_surcharge_with_scheduled_values_keeps_its_kind_in_the_preview_rule(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """The preview refuses the same list, as it cannot be saved."""
    stored = {**NETWORK, "schedule": [{"effective_date": "2027-01-01", "value": "0.1"}]}
    entry = await loaded_entry_with_prices(hass, upstream, stored)
    result = await open_options_step(hass, entry, "surcharges")

    [message] = await preview(
        hass,
        hass_ws_client,
        result,
        {"surcharges": [scheduled({**VAT_ROW, "name": "Network"}, ("2027-01-01", 7))]},
    )

    assert message["error"]["message"] == {"base": "invalid_list"}


async def test_surcharge_actions_ask_nothing_of_entsoe(
    hass: HomeAssistant,
    upstream: FakeUpstream,
) -> None:
    """A real reload after submitting reprices from the cache without a request."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DE_LU.eic,
        data={CONF_SECURITY_TOKEN: "synthetic-secret"},
    )
    entry.add_to_hass(hass)
    await setup_entry(hass, entry)
    assert hass.states.get(CURRENT).state == "0.1"
    upstream.calls.clear()

    with patch(FETCH, new_callable=AsyncMock) as fetch:
        result = await open_options_step(hass, entry, "surcharges")
        result = await configure(hass, result, {"surcharges": [NETWORK_ROW]})
        await hass.async_block_till_done()
        fetch.assert_not_awaited()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"surcharges": [NETWORK]}
    assert hass.states.get(CURRENT).state == "0.22"
    assert upstream.calls == []


async def test_changing_only_a_scheduled_value_reloads_the_entry(
    hass: HomeAssistant,
    upstream: FakeUpstream,
) -> None:
    """Submitting a new scheduled value takes effect without a restart."""
    entry = surcharge_entry(hass, NETWORK)
    await setup_entry(hass, entry)
    assert hass.states.get(CURRENT).state == "0.22"
    upstream.calls.clear()

    result = await open_options_step(hass, entry, "surcharges")
    result = await configure(
        hass,
        result,
        {
            "surcharges": [
                {
                    **NETWORK_ROW,
                    "schedule": [{"effective_date": "2026-12-07", "value": 20}],
                }
            ]
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.states.get(CURRENT).state == "0.3"
    assert upstream.calls == []


START_PREVIEW = f"{DOMAIN}/start_preview"


async def loaded_entry_with_prices(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    *surcharges: dict[str, Any],
) -> MockConfigEntry:
    """Set up an entry whose cached day-ahead price is 0.0841 EUR/kWh."""
    upstream.responses[TODAY] = day_schedule(TODAY, "0.0841")
    entry = surcharge_entry(hass, *surcharges)
    await setup_entry(hass, entry)
    return entry


async def preview(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    flow: dict[str, Any],
    user_input: dict[str, Any],
    *,
    events: int = 1,
) -> list[dict[str, Any]]:
    """Subscribe like the frontend does and collect the messages it receives."""
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {
            "type": START_PREVIEW,
            "flow_id": flow["flow_id"],
            "flow_type": "options_flow",
            "user_input": user_input,
        }
    )
    messages = [await client.receive_json()]
    if messages[0]["success"]:
        messages += [await client.receive_json() for _ in range(events)]
    return messages


async def test_preview_prices_the_unsaved_list(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """The worked example: 0.0841 + 12 ct + 2.05 ct, then 19 % VAT, not saved."""
    entry = await loaded_entry_with_prices(hass, upstream, NETWORK)
    result = await open_options_step(hass, entry, "surcharges")

    result_message, event = await preview(
        hass,
        hass_ws_client,
        result,
        {"surcharges": [NETWORK_ROW, STROMSTEUER_ROW, VAT_ROW]},
    )

    assert result_message["success"] is True
    assert event["event"] == {
        "state": "0.267274",
        "domain": "sensor",
        "attributes": {
            "friendly_name": "Current price",
            "unit_of_measurement": "EUR/kWh",
            "day_ahead_price": 0.0841,
            "surcharges": {"Network": 0.12, "Stromsteuer": 0.0205, "VAT": 0.042674},
        },
    }
    assert entry.options["surcharges"] == [NETWORK]


@pytest.mark.parametrize(
    ("effective_date", "price"),
    [
        # Effective today, so it already applies to the current interval.
        ("2026-12-07", "0.2841"),
        # Effective tomorrow, so the current price keeps the base value.
        ("2026-12-08", "0.2041"),
    ],
)
async def test_preview_applies_values_effective_at_the_current_interval(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    hass_ws_client: WebSocketGenerator,
    effective_date: str,
    price: str,
) -> None:
    """A fixed 12 ct becomes 20 ct on the effective date: 0.0841 + 0.2 or 0.12."""
    entry = await loaded_entry_with_prices(hass, upstream)
    result = await open_options_step(hass, entry, "surcharges")
    row = {
        **NETWORK_ROW,
        "schedule": [{"effective_date": effective_date, "value": 20}],
    }

    _, event = await preview(hass, hass_ws_client, result, {"surcharges": [row]})

    assert event["event"]["state"] == price


async def test_preview_of_an_empty_list_is_the_day_ahead_price(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """With the last surcharge deleted, the tariff equals the day-ahead price."""
    entry = await loaded_entry_with_prices(hass, upstream, NETWORK)
    result = await open_options_step(hass, entry, "surcharges")

    _, event = await preview(hass, hass_ws_client, result, {"surcharges": []})

    assert event["event"]["state"] == "0.0841"
    assert event["event"]["attributes"]["surcharges"] == {}


async def test_preview_uses_the_combined_current_interval(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],
    hass_ws_client: WebSocketGenerator,
) -> None:
    """ENTSO-E lacks the present hour, so SMARD's 0.0841 is previewed."""
    today = day_schedule(TODAY, "0.50")
    sources[DataSource.ENTSOE].responses[TODAY] = replace(
        today,
        status=ScheduleStatus.PARTIAL,
        intervals=today.intervals[:13] + today.intervals[14:],
    )
    sources[DataSource.SMARD].responses[TODAY] = day_schedule(TODAY, "0.0841")
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DE_LU.eic,
        data={
            CONF_SECURITY_TOKEN: "synthetic-secret",
            CONF_SOURCE_PRIORITY: ["entsoe", "smard"],
        },
        options={"surcharges": [NETWORK]},
    )
    entry.add_to_hass(hass)
    await setup_entry(hass, entry)
    result = await open_options_step(hass, entry, "surcharges")

    _, event = await preview(
        hass, hass_ws_client, result, {"surcharges": [NETWORK_ROW, STROMSTEUER_ROW]}
    )

    assert event["event"]["state"] == "0.2246"
    assert event["event"]["attributes"]["day_ahead_price"] == 0.0841


@pytest.mark.parametrize(
    "user_input",
    [
        {"surcharges": [{"name": "", "kind": "fixed", "value": 1}]},
        {"surcharges": [NETWORK_ROW, {**NETWORK_ROW, "name": "network"}]},
        {"surcharges": [{"name": "New", "kind": "fixed", "value": "x"}]},
        {"surcharges": [{**VAT_ROW, "value": 1001}]},
        {
            "surcharges": [
                {
                    **NETWORK_ROW,
                    "schedule": [
                        {"effective_date": "2027-01-01", "value": 1},
                        {"effective_date": "2027-01-01", "value": 2},
                    ],
                }
            ]
        },
        {"surcharges": "not a list"},
        {"surcharges": ["not a row"]},
    ],
)
async def test_invalid_list_previews_the_validation_error_not_a_price(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    hass_ws_client: WebSocketGenerator,
    user_input: dict[str, Any],
) -> None:
    """The error is general, as the frontend cannot fill in a surcharge's name."""
    entry = await loaded_entry_with_prices(hass, upstream, NETWORK)
    result = await open_options_step(hass, entry, "surcharges")

    [message] = await preview(hass, hass_ws_client, result, user_input)

    assert message["success"] is False
    assert message["error"] == {
        "code": "invalid_user_input",
        "message": {"base": "invalid_list"},
    }


@pytest.mark.parametrize(
    ("language", "message"),
    [
        ("en", "No current price is known yet."),
        ("de", "Es ist noch kein aktueller Preis bekannt."),
    ],
)
async def test_preview_without_a_current_price_says_so(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    hass_ws_client: WebSocketGenerator,
    language: str,
    message: str,
) -> None:
    """With only early-morning prices cached nothing covers the present."""
    hass.config.language = language
    morning = day_schedule(TODAY)
    upstream.responses[TODAY] = replace(
        morning, status=ScheduleStatus.PARTIAL, intervals=morning.intervals[:6]
    )
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.NO_DATA)
    entry = surcharge_entry(hass)
    await setup_entry(hass, entry)
    result = await open_options_step(hass, entry, "surcharges")

    _, event = await preview(
        hass, hass_ws_client, result, {"surcharges": [NETWORK_ROW]}
    )

    assert event["event"] == {"error": message}


async def start_reauth(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, Any]:
    """Start reauthentication of an entry."""
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
    )


async def test_reauth_replaces_the_token_and_keeps_the_sources(
    hass: HomeAssistant,
) -> None:
    """Reauth of an entry with ENTSO-E asks for a new token and keeps the rest."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DE_LU.eic,
        data={
            CONF_SECURITY_TOKEN: "old",
            CONF_SOURCE_PRIORITY: ["entsoe", "energy_charts"],
        },
    )
    entry.add_to_hass(hass)

    result = await start_reauth(hass, entry)
    assert result["step_id"] == "reauth_confirm"
    with patch(FETCH, new_callable=AsyncMock), patch(SETUP_ENTRY, return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_SECURITY_TOKEN: "new"}
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data == {
        CONF_SECURITY_TOKEN: "new",
        CONF_SOURCE_PRIORITY: ["entsoe", "energy_charts"],
    }


async def test_reauth_of_an_entry_that_does_not_use_entsoe_is_refused(
    hass: HomeAssistant,
) -> None:
    """Without ENTSO-E there is no token to replace, so no form is shown."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DE_LU.eic,
        data={CONF_SOURCE_PRIORITY: ["smard", "energy_charts"]},
    )
    entry.add_to_hass(hass)

    result = await start_reauth(hass, entry)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_not_applicable"
