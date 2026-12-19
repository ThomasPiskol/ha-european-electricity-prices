"""Verify changing data sources and their priority through the options flow."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.german_electricity_prices.const import (
    CONF_DATA_SOURCES,
    CONF_SECURITY_TOKEN,
    CONF_SOURCE_PRIORITY,
    DOMAIN,
)
from custom_components.german_electricity_prices.price_models import DE_LU
from custom_components.german_electricity_prices.price_source import (
    DataSource,
    PriceAuthenticationError,
)

from .conftest import TODAY, TOKEN, FakeUpstream, day_schedule, setup_entry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

PREFIX = "german_electricity_prices"
CURRENT = f"sensor.{PREFIX}_current_price"
NEW_TOKEN = "another-synthetic-secret"  # noqa: S105 -- Synthetic credential.


def add_entry(hass: HomeAssistant, *priority: DataSource) -> MockConfigEntry:
    """Add an entry for the given sources, with a token when ENTSO-E is among them."""
    data: dict[str, Any] = {CONF_SOURCE_PRIORITY: [s.value for s in priority]}
    if DataSource.ENTSOE in priority:
        data[CONF_SECURITY_TOKEN] = TOKEN
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DE_LU.eic, data=data)
    entry.add_to_hass(hass)
    return entry


async def choose(
    hass: HomeAssistant, entry: MockConfigEntry, step: str
) -> dict[str, Any]:
    """Open the options menu and choose one of its entries."""
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": step}
    )


async def submit(
    hass: HomeAssistant, result: dict[str, Any], user_input: dict[str, Any]
) -> dict[str, Any]:
    """Submit a form of the options flow and let the reload settle."""
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input
    )
    await hass.async_block_till_done()
    return result


def source_entities(hass: HomeAssistant, entry: MockConfigEntry, source: str) -> list:
    """Return the registry entries of one data source's entities."""
    return [
        item
        for item in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
        if f"-{source}-" in item.unique_id
    ]


async def test_removing_smard_removes_its_entities_and_cache(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
    hass_storage: dict[str, Any],
) -> None:
    """The entities and the stored prices of the removed source are gone."""
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)
    await setup_entry(hass, entry)
    cache = f"{DOMAIN}.{entry.entry_id}.smard"
    assert len(source_entities(hass, entry, "smard")) == 4
    assert hass.states.get(f"sensor.{PREFIX}_smard_current_price") is not None
    assert cache in hass_storage

    result = await choose(hass, entry, "data_sources")
    result = await submit(hass, result, {CONF_DATA_SOURCES: ["entsoe"]})
    assert result["step_id"] == "confirm_remove_sources"
    assert result["description_placeholders"] == {"sources": "SMARD"}
    result = await submit(hass, result, {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data == {
        CONF_SOURCE_PRIORITY: ["entsoe"],
        CONF_SECURITY_TOKEN: TOKEN,
    }
    assert source_entities(hass, entry, "smard") == []
    assert hass.states.get(f"sensor.{PREFIX}_smard_current_price") is None
    assert hass.states.get(f"sensor.{PREFIX}_entso_e_current_price") is not None
    assert cache not in hass_storage
    assert hass.states.get(CURRENT).state == "0.1"


async def test_removing_entsoe_deletes_the_stored_token(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """Without ENTSO-E the entry keeps no credential."""
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)
    await setup_entry(hass, entry)

    result = await choose(hass, entry, "data_sources")
    result = await submit(hass, result, {CONF_DATA_SOURCES: ["smard"]})
    assert result["description_placeholders"] == {"sources": "ENTSO-E"}
    await submit(hass, result, {})

    assert entry.data == {CONF_SOURCE_PRIORITY: ["smard"]}
    assert source_entities(hass, entry, "entsoe") == []
    assert hass.states.get(f"sensor.{PREFIX}_entso_e_current_price") is None
    assert hass.states.get(CURRENT).attributes["data_source"] == "smard"


async def test_the_last_source_cannot_be_removed(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """Selecting nothing shows an error and changes nothing."""
    entry = add_entry(hass, DataSource.SMARD)
    await setup_entry(hass, entry)
    before = dict(entry.data)

    result = await choose(hass, entry, "data_sources")
    assert result["data_schema"]({CONF_DATA_SOURCES: ["smard"]})
    result = await submit(hass, result, {CONF_DATA_SOURCES: []})

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "data_sources"
    assert result["errors"] == {CONF_DATA_SOURCES: "no_data_source"}
    assert entry.data == before
    assert len(source_entities(hass, entry, "smard")) == 4


async def test_adding_entsoe_asks_for_a_token_and_validates_it(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """A rejected token keeps the form open; a valid one adds the source last."""
    entry = add_entry(hass, DataSource.SMARD)
    await setup_entry(hass, entry)
    sources[DataSource.ENTSOE].responses[TODAY] = day_schedule(TODAY, "0.20")
    entsoe = sources[DataSource.ENTSOE]

    result = await choose(hass, entry, "data_sources")
    assert result["data_schema"].schema[CONF_DATA_SOURCES].config["multiple"]
    result = await submit(hass, result, {CONF_DATA_SOURCES: ["smard", "entsoe"]})
    assert result["step_id"] == "token"

    entsoe.fail_all(PriceAuthenticationError())
    result = await submit(hass, result, {CONF_SECURITY_TOKEN: "rejected-secret"})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "token"
    assert result["errors"] == {"base": "auth"}
    assert entry.data == {CONF_SOURCE_PRIORITY: ["smard"]}

    entsoe.responses.update({TODAY: day_schedule(TODAY, "0.20")})
    entsoe.default = None
    result = await submit(hass, result, {CONF_SECURITY_TOKEN: NEW_TOKEN})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.data == {
        CONF_SOURCE_PRIORITY: ["smard", "entsoe"],
        CONF_SECURITY_TOKEN: NEW_TOKEN,
    }
    assert entry.state is ConfigEntryState.LOADED
    assert len(source_entities(hass, entry, "entsoe")) == 4
    assert hass.states.get(f"sensor.{PREFIX}_entso_e_current_price").state == "0.2"
    assert hass.states.get(CURRENT).attributes["data_source"] == "smard"


async def test_adding_a_source_without_credentials_asks_nothing(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """SMARD needs no token, and the entry keeps its other settings."""
    entry = add_entry(hass, DataSource.ENERGY_CHARTS)
    await setup_entry(hass, entry)

    result = await choose(hass, entry, "data_sources")
    result = await submit(hass, result, {CONF_DATA_SOURCES: ["energy_charts", "smard"]})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.data == {CONF_SOURCE_PRIORITY: ["energy_charts", "smard"]}
    assert len(source_entities(hass, entry, "smard")) == 4
    assert sources[DataSource.ENTSOE].calls == []


async def test_the_menu_orders_sources_only_when_there_are_several(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """Data sources come first, source priority needs two sources to order."""
    single = await hass.config_entries.options.async_init(
        add_entry(hass, DataSource.SMARD).entry_id
    )

    assert single["menu_options"] == ["data_sources", "add_surcharge"]


async def test_the_menu_offers_source_priority_with_several_sources(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """Both source entries come before the surcharge entries."""
    entry = add_entry(hass, DataSource.SMARD, DataSource.ENERGY_CHARTS)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert result["menu_options"] == [
        "data_sources",
        "source_priority",
        "add_surcharge",
    ]


async def test_reordering_changes_which_source_the_combined_price_follows(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """Both sources hold the present interval; the first in priority wins."""
    sources[DataSource.SMARD].responses[TODAY] = day_schedule(TODAY, "0.20")
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)
    await setup_entry(hass, entry)
    assert hass.states.get(CURRENT).state == "0.1"
    assert hass.states.get(CURRENT).attributes["data_source"] == "entsoe"
    calls = [len(source.calls) for source in sources.values()]

    result = await choose(hass, entry, "source_priority")
    positions = result["data_schema"].schema["position"].config
    assert (positions["min"], positions["max"]) == (1, 2)
    assert [
        item["label"]
        for item in result["data_schema"].schema["source"].config["options"]
    ] == [
        "1. ENTSO-E",
        "2. SMARD",
    ]
    result = await submit(hass, result, {"source": "smard", "position": 1})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.data[CONF_SOURCE_PRIORITY] == ["smard", "entsoe"]
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(CURRENT).state == "0.2"
    assert hass.states.get(CURRENT).attributes["data_source"] == "smard"
    assert [len(source.calls) for source in sources.values()] == calls
