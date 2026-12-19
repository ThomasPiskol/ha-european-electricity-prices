"""Verify the per-source and combined entities through states with scripted sources."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.german_electricity_prices.const import (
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
    from collections.abc import Collection
    from datetime import date

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant

ENTSOE_ATTRIBUTION = "Data: ENTSO-E Transparency Platform"
SMARD_ATTRIBUTION = "Data: Bundesnetzagentur | SMARD.de, CC BY 4.0"
ENERGY_CHARTS_ATTRIBUTION = (
    "Data: Energy-Charts.info (Fraunhofer ISE), Bundesnetzagentur | SMARD.de, CC BY 4.0"
)
PREFIX = "german_electricity_prices"
CURRENT = f"sensor.{PREFIX}_current_price"
NEXT = f"sensor.{PREFIX}_next_price"
HORIZON = f"sensor.{PREFIX}_price_horizon"
TOMORROW_AVAILABLE = f"binary_sensor.{PREFIX}_tomorrow_data_available"
ALL_SOURCES = (DataSource.ENTSOE, DataSource.SMARD, DataSource.ENERGY_CHARTS)


def source_entity(source: str, name: str, platform: str = "sensor") -> str:
    """Return the default entity ID of a source's entity."""
    return f"{platform}.{PREFIX}_{source}_{name}"


def hours_of(day: date, price: str, hours: Collection[int]) -> PriceSchedule:
    """
    Return a partial day that holds only the hourly intervals of the given hours.

    Hours count from the Berlin midnight that starts the delivery day.
    """
    full = day_schedule(day, price)
    kept = tuple(
        interval for hour, interval in enumerate(full.intervals) if hour in hours
    )
    status = ScheduleStatus.COMPLETE if len(kept) == 24 else ScheduleStatus.PARTIAL
    return PriceSchedule(full.zone, day, full.start, full.end, "EUR", status, kept)


def add_entry(hass: HomeAssistant, *priority: DataSource) -> MockConfigEntry:
    """Add an entry for the given sources, with a token when ENTSO-E is among them."""
    data: dict[str, object] = {CONF_SOURCE_PRIORITY: [s.value for s in priority]}
    if DataSource.ENTSOE in priority:
        data[CONF_SECURITY_TOKEN] = TOKEN
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DE_LU.eic, data=data)
    entry.add_to_hass(hass)
    return entry


async def test_a_source_has_its_own_named_current_price_with_its_attribution(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """The SMARD current price is named with the source and credits it."""
    entry = add_entry(hass, DataSource.SMARD)

    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    state = hass.states.get(f"sensor.{PREFIX}_smard_current_price")
    assert state is not None
    assert state.name == "German Electricity Prices SMARD current price"
    assert state.state == "0.1"
    assert state.attributes["attribution"] == SMARD_ATTRIBUTION
    assert state.attributes["unit_of_measurement"] == "EUR/kWh"


# The clock stands at 13:30 Berlin (12:30 UTC), which is Berlin hour 13 of
# 2026-12-07; the interval 13:00-14:00 Berlin holds the present instant.
PRESENT = 13


def without_the_present_interval(price: str) -> PriceSchedule:
    """Return today with every hour but the one that holds the present instant."""
    return hours_of(TODAY, price, [h for h in range(24) if h != PRESENT])


async def test_the_gap_in_the_best_sources_is_filled_by_the_next_one(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """ENTSO-E and SMARD lack the present interval: Energy-Charts supplies it."""
    sources[DataSource.ENTSOE].responses[TODAY] = without_the_present_interval("0.10")
    sources[DataSource.SMARD].responses[TODAY] = without_the_present_interval("0.20")
    sources[DataSource.ENERGY_CHARTS].responses[TODAY] = day_schedule(TODAY, "0.30")
    entry = add_entry(hass, *ALL_SOURCES)

    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    current = hass.states.get(CURRENT)
    assert current.state == "0.3"
    assert current.attributes["data_source"] == "energy_charts"
    following = hass.states.get(NEXT)
    assert following.state == "0.1"
    assert following.attributes["data_source"] == "entsoe"
    assert hass.states.get(source_entity("entso_e", "current_price")).state == (
        STATE_UNAVAILABLE
    )
    assert hass.states.get(source_entity("smard", "current_price")).state == (
        STATE_UNAVAILABLE
    )
    assert hass.states.get(source_entity("energy_charts", "current_price")).state == (
        "0.3"
    )


async def test_one_failing_source_leaves_the_others_and_the_combination_intact(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """ENTSO-E fails while SMARD succeeds: only ENTSO-E reports an error."""
    sources[DataSource.ENTSOE].fail_all(PriceCommunicationError("down"))
    sources[DataSource.SMARD].responses[TODAY] = day_schedule(TODAY, "0.20")
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)

    assert await setup_entry(hass, entry) is ConfigEntryState.LOADED

    entsoe_status = hass.states.get(source_entity("entso_e", "refresh_status"))
    assert entsoe_status.state == "error"
    assert entsoe_status.attributes["error_category"] == "communication"
    assert hass.states.get(source_entity("smard", "refresh_status")).state == "ok"
    assert hass.states.get(source_entity("entso_e", "current_price")).state == (
        STATE_UNAVAILABLE
    )
    assert hass.states.get(source_entity("smard", "current_price")).state == "0.2"
    assert (
        hass.states.get(source_entity("entso_e", "last_successful_refresh")).state
        == STATE_UNKNOWN
    )
    assert (
        hass.states.get(source_entity("smard", "last_successful_refresh")).state
        != STATE_UNKNOWN
    )
    combined = hass.states.get(CURRENT)
    assert combined.state == "0.2"
    assert combined.attributes["data_source"] == "smard"


async def test_tomorrow_is_available_when_only_the_combination_covers_it(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """Two partial days from different sources add up to a complete day."""
    sources[DataSource.ENTSOE].responses[TOMORROW] = hours_of(
        TOMORROW, "0.10", range(12)
    )
    sources[DataSource.SMARD].responses[TOMORROW] = hours_of(
        TOMORROW, "0.20", range(10, 24)
    )
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)

    await setup_entry(hass, entry)

    assert hass.states.get(TOMORROW_AVAILABLE).state == "on"


async def test_tomorrow_is_unavailable_while_the_combination_has_a_gap(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """A gap that no source fills keeps tomorrow-data availability off."""
    sources[DataSource.ENTSOE].responses[TOMORROW] = hours_of(
        TOMORROW, "0.10", range(12)
    )
    sources[DataSource.SMARD].responses[TOMORROW] = hours_of(
        TOMORROW, "0.20", range(13, 24)
    )
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)

    await setup_entry(hass, entry)

    assert hass.states.get(TOMORROW_AVAILABLE).state == "off"


async def test_a_new_entry_names_its_entities_in_english(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """Combined entities keep their IDs; each source adds four with its name."""
    entry = add_entry(hass, *ALL_SOURCES)

    await setup_entry(hass, entry)

    registry = er.async_get(hass)
    assert sorted(
        e.entity_id for e in er.async_entries_for_config_entry(registry, entry.entry_id)
    ) == sorted(
        [
            f"sensor.{PREFIX}_current_price",
            f"sensor.{PREFIX}_next_price",
            f"sensor.{PREFIX}_minimum_price_today",
            f"sensor.{PREFIX}_maximum_price_today",
            f"sensor.{PREFIX}_average_price_today",
            f"sensor.{PREFIX}_price_horizon",
            f"binary_sensor.{PREFIX}_tomorrow_data_available",
            *(
                f"sensor.{PREFIX}_{source}_{name}"
                for source in ("entso_e", "smard", "energy_charts")
                for name in (
                    "current_price",
                    "price_horizon",
                    "refresh_status",
                    "last_successful_refresh",
                )
            ),
        ]
    )
    assert (
        hass.states.get(source_entity("energy_charts", "current_price")).name
        == "German Electricity Prices Energy-Charts current price"
    )
    assert (
        hass.states.get(source_entity("entso_e", "refresh_status")).name
        == "German Electricity Prices ENTSO-E refresh status"
    )


async def test_every_entity_belongs_to_one_device_and_source_ids_carry_the_source(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """One device holds all entities; per-source unique IDs add the source key."""
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)

    await setup_entry(hass, entry)

    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, entry.entry_id)
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 1
    assert devices[0].name == "German Electricity Prices"
    assert {e.device_id for e in entities} == {devices[0].id}
    prefix = f"{entry.entry_id}-{entry.unique_id}"
    assert {e.unique_id for e in entities} == {
        f"{prefix}-current_price",
        f"{prefix}-next_price",
        f"{prefix}-today_minimum_price",
        f"{prefix}-today_maximum_price",
        f"{prefix}-today_average_price",
        f"{prefix}-price_horizon",
        f"{prefix}-tomorrow_data_available",
        *(
            f"{prefix}-{source}-{key}"
            for source in ("entsoe", "smard")
            for key in (
                "current_price",
                "price_horizon",
                "refresh_status",
                "last_successful_refresh",
            )
        ),
    }


async def test_german_system_names_source_entities_in_german(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """A German system names a source's entities in German, keeping the source."""
    hass.config.language = "de"
    entry = add_entry(hass, DataSource.SMARD)

    await setup_entry(hass, entry)

    state = hass.states.get(f"sensor.{PREFIX}_smard_aktueller_preis")
    assert state.name == "German Electricity Prices SMARD aktueller Preis"
    assert hass.states.get(f"sensor.{PREFIX}_smard_aktualisierungsstatus") is not None
    assert hass.states.get(f"sensor.{PREFIX}_aktueller_preis") is not None


async def test_the_combination_has_no_refresh_entities_of_its_own(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """Refresh health is reported per source only."""
    entry = add_entry(hass, DataSource.SMARD, DataSource.ENERGY_CHARTS)

    await setup_entry(hass, entry)

    assert hass.states.get(f"sensor.{PREFIX}_refresh_status") is None
    assert hass.states.get(f"sensor.{PREFIX}_last_successful_refresh") is None


async def test_every_entity_credits_its_source_and_the_combination_all_of_them(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """A source's entities carry its attribution; combined ones carry every one."""
    entry = add_entry(hass, *ALL_SOURCES)

    await setup_entry(hass, entry)

    for source, attribution in (
        ("entso_e", ENTSOE_ATTRIBUTION),
        ("smard", SMARD_ATTRIBUTION),
        ("energy_charts", ENERGY_CHARTS_ATTRIBUTION),
    ):
        for name in (
            "current_price",
            "price_horizon",
            "refresh_status",
            "last_successful_refresh",
        ):
            state = hass.states.get(source_entity(source, name))
            assert state.attributes["attribution"] == attribution
    for entity_id in (
        CURRENT,
        NEXT,
        HORIZON,
        f"sensor.{PREFIX}_average_price_today",
        TOMORROW_AVAILABLE,
    ):
        attribution = hass.states.get(entity_id).attributes["attribution"]
        for text in (ENTSOE_ATTRIBUTION, SMARD_ATTRIBUTION, ENERGY_CHARTS_ATTRIBUTION):
            assert text in attribution
    assert hass.states.get(f"sensor.{PREFIX}_entso_e_current_price")


async def test_the_combined_schedule_names_the_source_of_each_interval(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """Each combined interval has its data source; a source's own do not."""
    sources[DataSource.ENTSOE].responses[TODAY] = without_the_present_interval("0.10")
    sources[DataSource.ENERGY_CHARTS].responses[TODAY] = day_schedule(TODAY, "0.30")
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.ENERGY_CHARTS)

    await setup_entry(hass, entry)

    combined = hass.states.get(HORIZON).attributes["prices"]
    by_start = {p["start"]: p for p in combined}
    assert len(combined) == 48
    assert by_start["2026-12-07T12:00:00+00:00"]["data_source"] == "energy_charts"
    assert by_start["2026-12-07T11:00:00+00:00"]["data_source"] == "entsoe"
    assert by_start["2026-12-07T13:00:00+00:00"]["data_source"] == "entsoe"
    assert by_start["2026-12-08T12:00:00+00:00"]["data_source"] == "entsoe"
    own = hass.states.get(source_entity("entso_e", "price_horizon")).attributes[
        "prices"
    ]
    assert len(own) == 47
    assert all("data_source" not in p for p in own)
    assert "2026-12-07T12:00:00+00:00" not in {p["start"] for p in own}


async def test_the_combination_follows_a_source_that_recovers(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],
    clock: FrozenDateTimeFactory,
) -> None:
    """The combined price moves to ENTSO-E once its own refresh succeeds."""
    sources[DataSource.ENTSOE].fail_all(PriceCommunicationError("down"))
    sources[DataSource.SMARD].responses[TODAY] = day_schedule(TODAY, "0.20")
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)
    await setup_entry(hass, entry)
    assert hass.states.get(CURRENT).attributes["data_source"] == "smard"

    sources[DataSource.ENTSOE].default = None
    sources[DataSource.ENTSOE].responses = {
        TODAY: day_schedule(TODAY, "0.10"),
        TOMORROW: day_schedule(TOMORROW, "0.10"),
    }
    await advance(hass, clock, timedelta(minutes=5))

    assert hass.states.get(source_entity("entso_e", "refresh_status")).state == "ok"
    current = hass.states.get(CURRENT)
    assert current.state == "0.1"
    assert current.attributes["data_source"] == "entsoe"


async def test_the_combination_follows_a_lower_source_that_fills_a_gap(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],
    clock: FrozenDateTimeFactory,
) -> None:
    """Any source's update refreshes the combined entities, not only the first's."""
    sources[DataSource.ENTSOE].responses[TODAY] = without_the_present_interval("0.10")
    sources[DataSource.SMARD].fail_all(PriceCommunicationError("down"))
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)
    await setup_entry(hass, entry)
    assert hass.states.get(CURRENT).state == STATE_UNAVAILABLE

    sources[DataSource.SMARD].default = None
    sources[DataSource.SMARD].responses = {
        TODAY: day_schedule(TODAY, "0.20"),
        TOMORROW: day_schedule(TOMORROW, "0.20"),
    }
    await advance(hass, clock, timedelta(minutes=5))

    current = hass.states.get(CURRENT)
    assert current.state == "0.2"
    assert current.attributes["data_source"] == "smard"


async def test_the_combination_moves_to_the_next_source_at_an_interval_boundary(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],
    clock: FrozenDateTimeFactory,
) -> None:
    """At 14:00 Berlin the price comes from ENTSO-E again, without a fetch."""
    sources[DataSource.ENTSOE].responses[TODAY] = without_the_present_interval("0.10")
    sources[DataSource.ENERGY_CHARTS].responses[TODAY] = day_schedule(TODAY, "0.30")
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.ENERGY_CHARTS)
    await setup_entry(hass, entry)
    assert hass.states.get(CURRENT).state == "0.3"
    sources[DataSource.ENERGY_CHARTS].calls.clear()

    await advance(hass, clock, timedelta(minutes=29))
    assert hass.states.get(CURRENT).state == "0.3"
    await advance(hass, clock, timedelta(minutes=1))

    current = hass.states.get(CURRENT)
    assert current.state == "0.1"
    assert current.attributes["data_source"] == "entsoe"
    assert sources[DataSource.ENERGY_CHARTS].calls == []


async def test_known_prices_of_a_failing_source_still_feed_the_combination(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],
    clock: FrozenDateTimeFactory,
) -> None:
    """Price validity is separate from refresh health, also in the combination."""
    sources[DataSource.ENTSOE].responses[TODAY] = day_schedule(TODAY, "0.10")
    sources[DataSource.ENTSOE].responses[TOMORROW] = day_schedule(
        TOMORROW, status=ScheduleStatus.NO_DATA
    )
    sources[DataSource.SMARD].responses[TODAY] = day_schedule(TODAY, "0.20")
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)
    await setup_entry(hass, entry)

    sources[DataSource.ENTSOE].fail_all(PriceCommunicationError("down"))
    await advance(hass, clock, timedelta(minutes=30))

    assert hass.states.get(source_entity("entso_e", "refresh_status")).state == "error"
    assert hass.states.get(source_entity("smard", "refresh_status")).state == "ok"
    assert hass.states.get(source_entity("entso_e", "current_price")).state == "0.1"
    current = hass.states.get(CURRENT)
    assert current.state == "0.1"
    assert current.attributes["data_source"] == "entsoe"


async def test_every_price_entity_reports_the_dynamic_tariff(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """0.0841 EUR/kWh plus 12 ct, 2.05 ct and 19 % VAT is 0.267274 EUR/kWh."""
    for fake in sources.values():
        fake.responses[TODAY] = day_schedule(TODAY, "0.0841")
        fake.responses[TOMORROW] = day_schedule(TOMORROW, "0.0841")
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)
    hass.config_entries.async_update_entry(
        entry,
        options={
            "surcharges": [
                {"name": "Network", "kind": "fixed", "value": "0.12"},
                {"name": "Stromsteuer", "kind": "fixed", "value": "0.0205"},
                {"name": "VAT", "kind": "percent_of_subtotal", "value": "0.19"},
            ]
        },
    )

    await setup_entry(hass, entry)

    for entity_id in (
        CURRENT,
        NEXT,
        f"sensor.{PREFIX}_average_price_today",
        source_entity("entso_e", "current_price"),
        source_entity("smard", "current_price"),
    ):
        assert hass.states.get(entity_id).state == "0.267274"
    for entity_id in (
        HORIZON,
        source_entity("entso_e", "price_horizon"),
        source_entity("smard", "price_horizon"),
    ):
        prices = hass.states.get(entity_id).attributes["prices"]
        assert {p["price"] for p in prices} == {0.267274}
        assert {p["day_ahead_price"] for p in prices} == {0.0841}
