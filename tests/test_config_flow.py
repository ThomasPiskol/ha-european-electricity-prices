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


async def test_menu_hides_edit_remove_and_reorder_without_surcharges(
    hass: HomeAssistant,
) -> None:
    """With one source and no surcharge, only the two adding entries are offered."""
    entry = surcharge_entry(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["data_sources", "add_surcharge"]


async def test_menu_offers_every_entry_with_surcharges(hass: HomeAssistant) -> None:
    """Existing surcharges unlock editing, removing and reordering."""
    entry = surcharge_entry(hass, NETWORK)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["menu_options"] == [
        "data_sources",
        "add_surcharge",
        "edit_surcharge",
        "remove_surcharge",
        "reorder_surcharges",
    ]


async def test_add_aborts_with_an_explanation_at_twenty_surcharges(
    hass: HomeAssistant,
) -> None:
    """The twenty-first surcharge is refused before any form is shown."""
    entry = surcharge_entry(
        hass,
        *({**NETWORK, "name": f"Charge {number}"} for number in range(20)),
    )

    result = await open_options_step(hass, entry, "add_surcharge")

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "too_many_surcharges"


@pytest.mark.parametrize(
    ("kind", "user_input", "stored"),
    [
        ("fixed", {"name": "Network", "value": 12}, NETWORK),
        (
            "fixed",
            {"name": "Stromsteuer", "value": 2.05},
            {
                "name": "Stromsteuer",
                "kind": "fixed",
                "value": "0.0205",
                "absolute": False,
            },
        ),
        (
            "percent_of_day_ahead",
            {"name": "Margin", "value": 3, "absolute": True},
            MARGIN,
        ),
        ("percent_of_subtotal", {"name": "VAT", "value": 19}, VAT),
    ],
)
async def test_add_surcharge_appends_in_the_stored_format(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
    kind: str,
    user_input: dict[str, Any],
    stored: dict[str, Any],
) -> None:
    """Each kind has its own form; ct/kWh and % are stored as EUR and fractions."""
    entry = surcharge_entry(hass, {**NETWORK, "name": "First"})

    result = await open_options_step(hass, entry, "add_surcharge")
    assert result["step_id"] == "add_surcharge"
    result = await configure(hass, result, {"kind": kind})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == f"surcharge_{kind}"
    result = await configure(hass, result, user_input)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["surcharges"] == [{**NETWORK, "name": "First"}, stored]


@pytest.mark.parametrize(
    ("kind", "unit", "fields"),
    [
        ("fixed", "ct/kWh", {"name", "value"}),
        ("percent_of_day_ahead", "%", {"name", "value", "absolute"}),
        ("percent_of_subtotal", "%", {"name", "value"}),
    ],
)
async def test_forms_show_their_fields_and_the_unit_of_the_value(
    hass: HomeAssistant, kind: str, unit: str, fields: set[str]
) -> None:
    """The value is a decimal box input that names its unit."""
    entry = surcharge_entry(hass)
    result = await open_options_step(hass, entry, "add_surcharge")

    result = await configure(hass, result, {"kind": kind})

    schema = result["data_schema"].schema
    assert {str(key) for key in schema} == fields
    value = next(item for key, item in schema.items() if key == "value")
    assert value.config["unit_of_measurement"] == unit
    assert value.config["mode"] == "box"
    assert value.config["step"] == "any"


@pytest.mark.parametrize(
    ("kind", "user_input", "errors"),
    [
        ("fixed", {"name": "", "value": 1}, {"name": "empty_name"}),
        ("fixed", {"name": "   ", "value": 1}, {"name": "empty_name"}),
        ("fixed", {"name": "network", "value": 1}, {"name": "duplicate_name"}),
        ("fixed", {"name": "New", "value": float("nan")}, {"value": "invalid_value"}),
        ("fixed", {"name": "New", "value": float("inf")}, {"value": "invalid_value"}),
        (
            "percent_of_subtotal",
            {"name": "New", "value": 1000.5},
            {"value": "percentage_out_of_range"},
        ),
        (
            "percent_of_day_ahead",
            {"name": "New", "value": -100.5, "absolute": False},
            {"value": "percentage_out_of_range"},
        ),
    ],
)
async def test_invalid_input_shows_the_error_on_the_affected_field(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
    kind: str,
    user_input: dict[str, Any],
    errors: dict[str, str],
) -> None:
    """T-01's rules surface per field and nothing is stored."""
    entry = surcharge_entry(hass, NETWORK)
    result = await open_options_step(hass, entry, "add_surcharge")
    result = await configure(hass, result, {"kind": kind})

    result = await configure(hass, result, user_input)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors
    assert entry.options["surcharges"] == [NETWORK]


async def test_percentage_limits_are_accepted(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """-100 % and +1000 % are the inclusive limits."""
    entry = surcharge_entry(hass)
    for name, percent in (("Low", -100), ("High", 1000)):
        result = await open_options_step(hass, entry, "add_surcharge")
        result = await configure(hass, result, {"kind": "percent_of_subtotal"})
        result = await configure(hass, result, {"name": name, "value": percent})
        assert result["type"] is FlowResultType.CREATE_ENTRY

    assert [item["value"] for item in entry.options["surcharges"]] == ["-1", "10"]


async def test_edit_fills_the_form_and_keeps_kind_and_position(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """The current values come back in entered units; the kind is fixed."""
    entry = surcharge_entry(hass, NETWORK, MARGIN, VAT)

    result = await open_options_step(hass, entry, "edit_surcharge")
    assert result["step_id"] == "edit_surcharge"
    result = await configure(hass, result, {"surcharge": "1"})
    assert result["step_id"] == "surcharge_percent_of_day_ahead"
    assert defaults_of(result) == {"name": "Margin", "value": 3, "absolute": True}
    result = await configure(
        hass, result, {"name": "Margin 2", "value": 4.5, "absolute": False}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["surcharges"] == [
        NETWORK,
        {**MARGIN, "name": "Margin 2", "value": "0.045", "absolute": False},
        VAT,
    ]


async def test_edit_may_keep_its_own_name(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """Changing only the value is not a duplicate of itself."""
    entry = surcharge_entry(hass, NETWORK)
    result = await open_options_step(hass, entry, "edit_surcharge")
    result = await configure(hass, result, {"surcharge": "0"})

    result = await configure(hass, result, {"name": "Network", "value": 13})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["surcharges"] == [{**NETWORK, "value": "0.13"}]


async def test_edit_keeps_the_scheduled_values_of_the_surcharge(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """The form edits the base value only; stored scheduled values stay."""
    scheduled = {
        **NETWORK,
        "schedule": [{"effective_date": "2027-01-01", "value": "0.1"}],
    }
    entry = surcharge_entry(hass, scheduled)
    result = await open_options_step(hass, entry, "edit_surcharge")
    result = await configure(hass, result, {"surcharge": "0"})

    result = await configure(hass, result, {"name": "Network", "value": 13})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["surcharges"] == [{**scheduled, "value": "0.13"}]


async def test_remove_asks_for_confirmation_before_storing(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """Several surcharges can be removed in one go, after confirmation."""
    entry = surcharge_entry(hass, NETWORK, MARGIN, VAT)

    result = await open_options_step(hass, entry, "remove_surcharge")
    result = await configure(hass, result, {"surcharges": []})
    assert result["errors"] == {"surcharges": "nothing_selected"}
    result = await configure(hass, result, {"surcharges": ["0", "2"]})
    assert result["step_id"] == "confirm_remove"
    assert result["description_placeholders"] == {"names": "Network, VAT"}
    assert entry.options["surcharges"] == [NETWORK, MARGIN, VAT]
    result = await configure(hass, result, {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["surcharges"] == [MARGIN]


async def test_removing_the_last_surcharge_leaves_none(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """An empty list means no surcharges."""
    entry = surcharge_entry(hass, NETWORK)
    result = await open_options_step(hass, entry, "remove_surcharge")
    result = await configure(hass, result, {"surcharges": ["0"]})

    await configure(hass, result, {})

    assert entry.options["surcharges"] == []


async def test_reorder_moves_a_surcharge_to_a_position(
    hass: HomeAssistant,
    no_requests: AsyncMock,  # noqa: ARG001
) -> None:
    """Positions run from 1 to the number of surcharges."""
    entry = surcharge_entry(hass, NETWORK, MARGIN, VAT)

    result = await open_options_step(hass, entry, "reorder_surcharges")
    position = next(
        item for key, item in result["data_schema"].schema.items() if key == "position"
    )
    assert (position.config["min"], position.config["max"]) == (1, 3)
    result = await configure(hass, result, {"surcharge": "2", "position": 1})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["surcharges"] == [VAT, NETWORK, MARGIN]


async def test_surcharge_actions_ask_nothing_of_entsoe(
    hass: HomeAssistant,
    upstream: FakeUpstream,
) -> None:
    """A real reload after adding a surcharge reprices without any request."""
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
        result = await open_options_step(hass, entry, "add_surcharge")
        result = await configure(hass, result, {"kind": "fixed"})
        result = await configure(hass, result, {"name": "Network", "value": 12})
        await hass.async_block_till_done()
        fetch.assert_not_awaited()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"surcharges": [NETWORK]}
    assert hass.states.get(CURRENT).state == "0.22"
    assert upstream.calls == []


STROMSTEUER = {
    "name": "Stromsteuer",
    "kind": "fixed",
    "value": "0.0205",
    "absolute": False,
}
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


@pytest.mark.parametrize("kind", KINDS)
async def test_every_surcharge_form_declares_a_preview(
    hass: HomeAssistant, kind: str
) -> None:
    """Add and edit use the same forms, which both carry the preview."""
    entry = surcharge_entry(hass, NETWORK)
    result = await open_options_step(hass, entry, "add_surcharge")

    result = await configure(hass, result, {"kind": kind})

    assert result["preview"] == DOMAIN


async def test_preview_of_an_added_surcharge_follows_the_saved_ones(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """The T-01 worked example: VAT is previewed after the saved surcharges."""
    entry = await loaded_entry_with_prices(hass, upstream, NETWORK, STROMSTEUER)
    result = await open_options_step(hass, entry, "add_surcharge")
    result = await configure(hass, result, {"kind": "percent_of_subtotal"})

    result_message, event = await preview(
        hass, hass_ws_client, result, {"name": "VAT", "value": 19}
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
    assert entry.options["surcharges"] == [NETWORK, STROMSTEUER]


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
    result = await open_options_step(hass, entry, "add_surcharge")
    result = await configure(hass, result, {"kind": "fixed"})

    _, event = await preview(
        hass, hass_ws_client, result, {"name": "Stromsteuer", "value": 3}
    )

    assert event["event"]["state"] == "0.2341"
    assert event["event"]["attributes"]["day_ahead_price"] == 0.0841


async def test_preview_of_an_edited_surcharge_replaces_it_in_place(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """Stromsteuer 3 ct instead of 2.05 ct: (0.0841 + 0.12 + 0.03) * 1.19."""
    entry = await loaded_entry_with_prices(hass, upstream, NETWORK, STROMSTEUER, VAT)
    result = await open_options_step(hass, entry, "edit_surcharge")
    result = await configure(hass, result, {"surcharge": "1"})

    _, event = await preview(
        hass, hass_ws_client, result, {"name": "Stromsteuer", "value": 3}
    )

    assert event["event"]["state"] == "0.278579"
    assert event["event"]["attributes"]["surcharges"] == {
        "Network": 0.12,
        "Stromsteuer": 0.03,
        "VAT": 0.044479,
    }
    assert entry.options["surcharges"] == [NETWORK, STROMSTEUER, VAT]


@pytest.mark.parametrize(
    ("user_input", "errors"),
    [
        ({"name": "", "value": 1}, {"name": "empty_name"}),
        ({"name": "network", "value": 1}, {"name": "duplicate_name"}),
        ({"name": "New", "value": "x"}, {"value": "invalid_value"}),
    ],
)
async def test_invalid_input_previews_the_validation_error_not_a_price(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    hass_ws_client: WebSocketGenerator,
    user_input: dict[str, Any],
    errors: dict[str, str],
) -> None:
    """The errors reach the form fields, as when submitting."""
    entry = await loaded_entry_with_prices(hass, upstream, NETWORK)
    result = await open_options_step(hass, entry, "add_surcharge")
    result = await configure(hass, result, {"kind": "fixed"})

    [message] = await preview(hass, hass_ws_client, result, user_input)

    assert message["success"] is False
    assert message["error"] == {"code": "invalid_user_input", "message": errors}


async def test_preview_without_a_name_reports_the_empty_name(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """A frontend that omits the untouched name field still gets a field error."""
    entry = await loaded_entry_with_prices(hass, upstream)
    result = await open_options_step(hass, entry, "add_surcharge")
    result = await configure(hass, result, {"kind": "fixed"})

    [message] = await preview(hass, hass_ws_client, result, {"value": 1})

    assert message["error"]["message"] == {"name": "empty_name"}


async def test_percentage_out_of_range_is_a_preview_error(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """The range rule of T-01 applies to the preview too."""
    entry = await loaded_entry_with_prices(hass, upstream)
    result = await open_options_step(hass, entry, "add_surcharge")
    result = await configure(hass, result, {"kind": "percent_of_subtotal"})

    [message] = await preview(
        hass, hass_ws_client, result, {"name": "VAT", "value": 1001}
    )

    assert message["error"]["message"] == {"value": "percentage_out_of_range"}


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
    result = await open_options_step(hass, entry, "add_surcharge")
    result = await configure(hass, result, {"kind": "fixed"})

    _, event = await preview(hass, hass_ws_client, result, {"name": "Fee", "value": 1})

    assert event["event"] == {"error": message}


async def test_preview_waits_for_a_value(
    hass: HomeAssistant,
    upstream: FakeUpstream,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """Before a value is typed the form shows no price and no error."""
    entry = await loaded_entry_with_prices(hass, upstream)
    result = await open_options_step(hass, entry, "add_surcharge")
    result = await configure(hass, result, {"kind": "fixed"})

    [message] = await preview(hass, hass_ws_client, result, {"name": ""}, events=0)

    assert message["success"] is True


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
