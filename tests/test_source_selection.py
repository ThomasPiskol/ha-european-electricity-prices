"""Verify which data sources an entry runs, through setup with scripted sources."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.german_electricity_prices.const import (
    CONF_SECURITY_TOKEN,
    CONF_SOURCE_PRIORITY,
    DOMAIN,
)
from custom_components.german_electricity_prices.price_models import DE_LU
from custom_components.german_electricity_prices.price_source import (
    DataSource,
    PriceAuthenticationError,
    PriceCommunicationError,
)

from .conftest import (
    TODAY,
    TOKEN,
    TOMORROW,
    FakeUpstream,
    advance,
    day_schedule,
    setup_entry,
)

if TYPE_CHECKING:
    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant

PRICE = "sensor.german_electricity_prices_current_price"
SMARD_ATTRIBUTION = "Data: Bundesnetzagentur | SMARD.de, CC BY 4.0"


def add_entry(
    hass: HomeAssistant, *priority: str, token: str | None = None
) -> MockConfigEntry:
    """Add an entry that stores the given source priority."""
    data: dict[str, object] = {CONF_SOURCE_PRIORITY: list(priority)}
    if token is not None:
        data[CONF_SECURITY_TOKEN] = token
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DE_LU.eic, data=data)
    entry.add_to_hass(hass)
    return entry


def running(entry: MockConfigEntry) -> list[DataSource]:
    """Return the data sources the entry runs, in source-priority order."""
    return [coordinator.data_source for coordinator in entry.runtime_data.coordinators]


async def test_smard_and_energy_charts_run_without_a_token(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """An entry without a token creates coordinators for its two sources only."""
    entry = add_entry(hass, "smard", "energy_charts")

    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    assert running(entry) == [DataSource.SMARD, DataSource.ENERGY_CHARTS]
    assert sources[DataSource.ENTSOE].calls == []
    assert sorted(sources[DataSource.SMARD].calls) == [TODAY, TOMORROW]
    assert sorted(sources[DataSource.ENERGY_CHARTS].calls) == [TODAY, TOMORROW]
    price = hass.states.get(PRICE)
    assert price.state == "0.1"
    assert SMARD_ATTRIBUTION in price.attributes["attribution"]


async def test_coordinators_follow_the_stored_source_priority(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """The stored order, not the declaration order, ranks the coordinators."""
    entry = add_entry(hass, "energy_charts", "entsoe", token=TOKEN)

    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    assert running(entry) == [DataSource.ENERGY_CHARTS, DataSource.ENTSOE]


async def test_entry_without_stored_sources_runs_entsoe_only(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    sources: dict[DataSource, FakeUpstream],
) -> None:
    """An entry created before the choice of sources keeps using ENTSO-E alone."""
    assert CONF_SOURCE_PRIORITY not in entry.data

    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    assert running(entry) == [DataSource.ENTSOE]
    assert sources[DataSource.SMARD].calls == []
    assert sources[DataSource.ENERGY_CHARTS].calls == []


@pytest.mark.parametrize("stored", [[], ["unknown"], "smard"])
async def test_stored_sources_without_a_data_source_fail_setup(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],
    stored: object,
) -> None:
    """Nothing usable stored means a setup error, never a request."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=DE_LU.eic, data={CONF_SOURCE_PRIORITY: stored}
    )
    entry.add_to_hass(hass)

    assert await setup_entry(hass, entry) is ConfigEntryState.SETUP_ERROR

    assert all(not fake.calls for fake in sources.values())


async def test_entsoe_without_a_token_asks_for_reauth(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """An entry that lists ENTSO-E without a token cannot run and asks for reauth."""
    entry = add_entry(hass, "entsoe", "smard")

    assert await setup_entry(hass, entry) is ConfigEntryState.SETUP_ERROR

    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_a_failing_source_does_not_stop_the_others_and_retries_alone(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],
    clock: FrozenDateTimeFactory,
) -> None:
    """The entry loads on one working source; the failed one recovers by itself."""
    entsoe, smard = sources[DataSource.ENTSOE], sources[DataSource.SMARD]
    entsoe.fail_all(PriceCommunicationError("offline"))
    entry = add_entry(hass, "entsoe", "smard", token=TOKEN)

    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    ranked = {c.data_source: c for c in entry.runtime_data.coordinators}
    assert ranked[DataSource.ENTSOE].last_update_success is False
    assert ranked[DataSource.SMARD].last_update_success is True
    smard_calls = len(smard.calls)

    entsoe.responses = {TODAY: day_schedule(TODAY), TOMORROW: day_schedule(TOMORROW)}
    entsoe.default = None
    entsoe.calls.clear()
    await advance(hass, clock, timedelta(hours=1))

    assert ranked[DataSource.ENTSOE].last_update_success is True
    assert sorted(entsoe.calls) == [TODAY, TOMORROW]
    assert len(smard.calls) == smard_calls


async def test_setup_retries_when_every_source_fails(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """With no working source there is nothing to show, so setup is retried."""
    for fake in sources.values():
        fake.fail_all(PriceCommunicationError("offline"))
    entry = add_entry(hass, "entsoe", "smard", "energy_charts", token=TOKEN)

    assert await setup_entry(hass, entry) is ConfigEntryState.SETUP_RETRY


async def test_rejected_token_starts_reauth_while_other_sources_run(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """ENTSO-E refusing the token asks for reauth without stopping SMARD."""
    sources[DataSource.ENTSOE].fail_all(PriceAuthenticationError("rejected"))
    entry = add_entry(hass, "entsoe", "smard", token=TOKEN)

    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
    smard = {c.data_source: c for c in entry.runtime_data.coordinators}[
        DataSource.SMARD
    ]
    assert smard.last_update_success is True


async def test_rejected_token_alone_fails_setup_and_asks_for_reauth(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """With ENTSO-E as the only source a rejected token is a setup error."""
    sources[DataSource.ENTSOE].fail_all(PriceAuthenticationError("rejected"))
    entry = add_entry(hass, "entsoe", token=TOKEN)

    assert await setup_entry(hass, entry) is ConfigEntryState.SETUP_ERROR

    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
