"""Verify the cached-schedule response action through Home Assistant."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import voluptuous as vol
import yaml
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.german_electricity_prices.const import (
    CONF_SECURITY_TOKEN,
    CONF_SOURCE_PRIORITY,
    DOMAIN,
)
from custom_components.german_electricity_prices.price_models import (
    DE_LU,
    ScheduleStatus,
)
from custom_components.german_electricity_prices.price_source import (
    DataSource,
    PriceCommunicationError,
)

from .conftest import START, TODAY, TOKEN, TOMORROW, day_schedule, setup_entry

if TYPE_CHECKING:
    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant

    from .conftest import FakeUpstream


async def get_prices(hass: HomeAssistant, **data: Any) -> dict[str, Any]:
    """Call the response action and return its response."""
    return await hass.services.async_call(
        DOMAIN, "get_prices", data, blocking=True, return_response=True
    )


def add_entry(hass: HomeAssistant, *priority: DataSource) -> MockConfigEntry:
    """Add an entry for the given sources, most preferred first."""
    data: dict[str, Any] = {CONF_SOURCE_PRIORITY: [s.value for s in priority]}
    if DataSource.ENTSOE in priority:
        data[CONF_SECURITY_TOKEN] = TOKEN
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DE_LU.eic, data=data)
    entry.add_to_hass(hass)
    return entry


async def test_today_response_has_the_documented_shape(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """A loaded entry returns today's verified intervals as UTC/EUR-per-kWh data."""
    upstream.responses[START.date()] = day_schedule(START.date(), "-0.05")
    await setup_entry(hass, entry)

    response = await get_prices(hass, config_entry_id=entry.entry_id, day="today")

    assert {key: value for key, value in response.items() if key != "intervals"} == {
        "zone": "DE_LU",
        "delivery_date": "2026-12-07",
        "timezone": "Europe/Berlin",
        "currency": "EUR",
        "unit": "EUR/kWh",
        "status": "complete",
        "data_sources": [
            {
                "data_source": "entsoe",
                "refresh_status": "ok",
                "last_successful_refresh": START.isoformat(),
                "error_category": None,
            }
        ],
    }
    intervals = response["intervals"]
    assert len(intervals) == 24
    assert intervals[0] == {
        "start": "2026-12-06T23:00:00+00:00",
        "end": "2026-12-07T00:00:00+00:00",
        "price": -0.05,
        "day_ahead_price": -0.05,
        "surcharges": {},
        "data_source": "entsoe",
    }
    assert intervals[-1]["end"] == "2026-12-07T23:00:00+00:00"
    assert [i["start"] for i in intervals] == sorted(i["start"] for i in intervals)


async def test_default_response_is_the_combined_schedule_with_each_sources_health(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """ENTSO-E is down: SMARD's prices win, and every source reports its health."""
    sources[DataSource.ENTSOE].fail_all(PriceCommunicationError("down"))
    sources[DataSource.SMARD].responses[TODAY] = day_schedule(TODAY, "0.20")
    sources[DataSource.ENERGY_CHARTS].responses[TODAY] = day_schedule(TODAY, "0.30")
    entry = add_entry(hass, *DataSource)
    await setup_entry(hass, entry)

    response = await get_prices(hass, config_entry_id=entry.entry_id, day="today")

    assert response["status"] == "complete"
    assert response["data_sources"] == [
        {
            "data_source": "entsoe",
            "refresh_status": "error",
            "error_category": "communication",
            "last_successful_refresh": None,
        },
        {
            "data_source": "smard",
            "refresh_status": "ok",
            "error_category": None,
            "last_successful_refresh": START.isoformat(),
        },
        {
            "data_source": "energy_charts",
            "refresh_status": "ok",
            "error_category": None,
            "last_successful_refresh": START.isoformat(),
        },
    ]
    assert len(response["intervals"]) == 24
    assert {(i["price"], i["data_source"]) for i in response["intervals"]} == {
        (0.20, "smard")
    }
    assert "refresh_status" not in response


async def test_combined_day_mixes_sources_interval_by_interval(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """A gap in the preferred source is filled by the next one, and says so."""
    sources[DataSource.ENTSOE].responses[TODAY] = day_schedule(
        TODAY, status=ScheduleStatus.PARTIAL
    )
    sources[DataSource.SMARD].responses[TODAY] = day_schedule(TODAY, "0.20")
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)
    await setup_entry(hass, entry)

    response = await get_prices(hass, config_entry_id=entry.entry_id, day="today")

    assert response["status"] == "complete"
    assert [i["data_source"] for i in response["intervals"]] == (
        ["entsoe"] * 14 + ["smard"] * 10
    )
    assert [i["price"] for i in response["intervals"]] == [0.10] * 14 + [0.20] * 10


async def test_a_selected_source_returns_its_own_schedule_and_health(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """The data_source field narrows the response to one source, unmixed."""
    sources[DataSource.ENTSOE].responses[TODAY] = day_schedule(TODAY, "0.10")
    sources[DataSource.SMARD].responses[TODAY] = day_schedule(
        TODAY, "0.20", ScheduleStatus.PARTIAL
    )
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)
    await setup_entry(hass, entry)

    response = await get_prices(
        hass, config_entry_id=entry.entry_id, day="today", data_source="smard"
    )

    assert response["status"] == "partial"
    assert response["data_sources"] == [
        {
            "data_source": "smard",
            "refresh_status": "ok",
            "error_category": None,
            "last_successful_refresh": START.isoformat(),
        }
    ]
    assert len(response["intervals"]) == 14
    assert {i["price"] for i in response["intervals"]} == {0.20}
    assert all("data_source" not in i for i in response["intervals"])


async def test_a_selected_source_reports_its_failure_but_serves_its_cache(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],
    clock: FrozenDateTimeFactory,
) -> None:
    """Restored prices of one source come with that source's error health."""
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)
    await setup_entry(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    clock.tick(timedelta(hours=3))
    sources[DataSource.SMARD].fail_all(PriceCommunicationError("offline"))
    await setup_entry(hass, entry)

    response = await get_prices(
        hass, config_entry_id=entry.entry_id, day="today", data_source="smard"
    )

    assert len(response["intervals"]) == 24
    assert response["data_sources"] == [
        {
            "data_source": "smard",
            "refresh_status": "error",
            "error_category": "communication",
            "last_successful_refresh": START.isoformat(),
        }
    ]


async def test_an_unselected_source_is_rejected_with_a_translated_error(
    hass: HomeAssistant, sources: dict[DataSource, FakeUpstream]
) -> None:
    """Energy-Charts is not used by the entry, so it cannot be asked for."""
    entry = add_entry(hass, DataSource.ENTSOE, DataSource.SMARD)
    await setup_entry(hass, entry)
    sources[DataSource.ENERGY_CHARTS].calls.clear()

    with pytest.raises(ServiceValidationError) as error:
        await get_prices(
            hass,
            config_entry_id=entry.entry_id,
            day="today",
            data_source="energy_charts",
        )

    assert error.value.translation_key == "data_source_not_selected"
    assert error.value.translation_placeholders == {"data_source": "Energy-Charts"}
    assert sources[DataSource.ENERGY_CHARTS].calls == []


async def test_a_value_that_is_no_data_source_fails_the_schema(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Only the known sources can be named at all."""
    await setup_entry(hass, entry)

    with pytest.raises(vol.Invalid):
        await get_prices(
            hass, config_entry_id=entry.entry_id, day="today", data_source="other"
        )


async def test_day_follows_the_berlin_date_not_the_utc_date(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Shortly after Berlin midnight, today is already the next UTC date's day."""
    clock.move_to(datetime(2026, 12, 7, 23, 30, tzinfo=UTC))
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, "0.30")
    await setup_entry(hass, entry)

    today = await get_prices(hass, config_entry_id=entry.entry_id, day="today")

    assert today["delivery_date"] == "2026-12-08"
    assert today["intervals"][0]["start"] == "2026-12-07T23:00:00+00:00"
    assert today["intervals"][0]["price"] == 0.30


@pytest.mark.parametrize(
    ("status", "count"),
    [(ScheduleStatus.NO_DATA, 0), (ScheduleStatus.PARTIAL, 14)],
)
async def test_publication_outcome_is_reported_with_only_verified_intervals(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    status: ScheduleStatus,
    count: int,
) -> None:
    """Explicit no-data is empty; partial coverage lists only what was published."""
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=status)
    await setup_entry(hass, entry)

    response = await get_prices(hass, config_entry_id=entry.entry_id, day="tomorrow")

    assert response["delivery_date"] == "2026-12-08"
    assert response["status"] == status.value
    assert len(response["intervals"]) == count
    assert response["data_sources"][0]["refresh_status"] == "ok"
    assert response["currency"] == "EUR"


async def test_offline_restored_data_reports_error_and_the_original_success(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Restored prices are served with error health, never as a fresh success."""
    await setup_entry(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)

    clock.tick(timedelta(hours=3))
    upstream.fail_all(PriceCommunicationError("offline"))
    await setup_entry(hass, entry)

    response = await get_prices(hass, config_entry_id=entry.entry_id, day="today")

    assert response["status"] == "complete"
    assert len(response["intervals"]) == 24
    assert response["data_sources"] == [
        {
            "data_source": "entsoe",
            "refresh_status": "error",
            "error_category": "communication",
            "last_successful_refresh": START.isoformat(),
        }
    ]


async def test_failed_day_without_snapshot_raises_while_the_other_is_served(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """A day that could not be retrieved is an error, not an empty schedule."""
    upstream.responses[TOMORROW] = PriceCommunicationError("offline")
    await setup_entry(hass, entry)

    today = await get_prices(hass, config_entry_id=entry.entry_id, day="today")
    assert today["data_sources"][0]["refresh_status"] == "error"
    assert today["data_sources"][0]["last_successful_refresh"] is None

    with pytest.raises(ServiceValidationError) as error:
        await get_prices(hass, config_entry_id=entry.entry_id, day="tomorrow")
    assert error.value.translation_key == "no_schedule"


async def test_invalid_day_is_rejected(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Only today and tomorrow can be requested."""
    await setup_entry(hass, entry)

    with pytest.raises(ServiceValidationError) as error:
        await get_prices(hass, config_entry_id=entry.entry_id, day="yesterday")
    assert error.value.translation_key == "invalid_day"


async def test_action_is_described_before_any_entry_exists_and_rejects_targets(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Unknown, foreign and unloaded targets fail explicitly, without a fallback."""
    foreign = MockConfigEntry(domain="other")
    foreign.add_to_hass(hass)
    await setup_entry(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    assert hass.services.has_service(DOMAIN, "get_prices")

    for entry_id, key in (
        (entry.entry_id, "entry_not_loaded"),
        (foreign.entry_id, "entry_not_found"),
        ("missing", "entry_not_found"),
    ):
        with pytest.raises(ServiceValidationError) as error:
            await get_prices(hass, config_entry_id=entry_id, day="today")
        assert error.value.translation_key == key

    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            DOMAIN, "get_prices", {"day": "today"}, blocking=True, return_response=True
        )


async def test_repeated_calls_use_the_cache_and_never_leak_the_token(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Calls cause no upstream traffic and expose no secret in data or errors."""
    await setup_entry(hass, entry)
    assert upstream.calls == [TODAY, TOMORROW]
    upstream.calls.clear()

    responses = [
        await get_prices(hass, config_entry_id=entry.entry_id, day=day)
        for day in ("today", "tomorrow", "today")
    ]
    messages = []
    for bad in ({"config_entry_id": "missing", "day": "today"}, {"day": "never"}):
        with pytest.raises(ServiceValidationError) as error:
            await get_prices(hass, **{"config_entry_id": entry.entry_id, **bad})
        messages.append(str(error.value))

    assert upstream.calls == []
    assert TOKEN not in json.dumps(responses) + "".join(messages) + caplog.text


async def test_records_carry_the_price_breakdown_in_configured_order(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """The T-01 worked example: 0.0841 + 12 ct + 2.05 ct + 19 % VAT."""
    upstream.responses[TODAY] = day_schedule(TODAY, "0.0841")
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

    response = await get_prices(hass, config_entry_id=entry.entry_id, day="today")

    assert response["intervals"][0] == {
        "start": "2026-12-06T23:00:00+00:00",
        "end": "2026-12-07T00:00:00+00:00",
        "price": 0.267274,
        "day_ahead_price": 0.0841,
        "surcharges": {"Network": 0.12, "Stromsteuer": 0.0205, "VAT": 0.042674},
        "data_source": "entsoe",
    }
    assert list(response["intervals"][0]["surcharges"]) == [
        "Network",
        "Stromsteuer",
        "VAT",
    ]


async def test_negative_day_ahead_interval_has_a_negative_vat_amount(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """-0.05 with 19 % VAT: -0.0095 VAT, tariff -0.0595, parts add up."""
    upstream.responses[TODAY] = day_schedule(TODAY, "-0.05")
    hass.config_entries.async_update_entry(
        entry,
        options={
            "surcharges": [
                {"name": "VAT", "kind": "percent_of_subtotal", "value": "0.19"}
            ]
        },
    )
    await setup_entry(hass, entry)

    response = await get_prices(hass, config_entry_id=entry.entry_id, day="today")

    record = response["intervals"][0]
    assert record["price"] == -0.0595
    assert record["day_ahead_price"] == -0.05
    assert record["surcharges"] == {"VAT": -0.0095}


PRICE_HORIZON = "sensor.german_electricity_prices_price_horizon"
CURRENT_PRICE = "sensor.german_electricity_prices_current_price"
NETWORK = {"name": "Network", "kind": "fixed", "value": "0.12"}
STROMSTEUER = {"name": "Stromsteuer", "kind": "fixed", "value": "0.0205"}
VAT = {"name": "VAT", "kind": "percent_of_subtotal", "value": "0.19"}


async def get_chart_card(hass: HomeAssistant, **data: Any) -> dict[str, Any]:
    """Call the chart card action and return its response."""
    return await hass.services.async_call(
        DOMAIN, "get_chart_card", data, blocking=True, return_response=True
    )


def plotted(card: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the series of a card that draw something in the chart."""
    return [
        series
        for series in card["series"]
        if series.get("show", {}).get("in_chart", True)
    ]


async def generated_card(hass: HomeAssistant, entry: MockConfigEntry) -> dict[str, Any]:
    """Return the card generated for an entry, ready to paste as it is."""
    response = await get_chart_card(hass, config_entry_id=entry.entry_id)
    assert response["type"] == "custom:apexcharts-card"
    assert "card" not in response
    return response


async def test_card_without_surcharges_has_only_the_day_ahead_area_and_the_line(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """The generated card keeps the example card's style and asks nothing of ENTSO-E."""
    await setup_entry(hass, entry)
    upstream.calls.clear()

    card = await get_chart_card(hass, config_entry_id=entry.entry_id)

    assert card["type"] == "custom:apexcharts-card"
    assert card["stacked"] is True
    assert card["graph_span"] == "48h"
    assert card["now"]["show"] is True
    axis = card["yaxis"][0]
    assert axis["id"] == "price"
    assert f'states["{PRICE_HORIZON}"]' in axis["max"]
    assert "Math.floor" in axis["min"]
    assert "Math.ceil" in axis["max"]
    assert [(s["name"], s["type"]) for s in plotted(card)] == [
        ("Day-ahead price", "area"),
        ("Dynamic tariff", "line"),
    ]
    assert {s["unit"] for s in card["series"]} == {"ct/kWh"}
    header = next(s for s in card["series"] if s not in plotted(card))
    assert header["entity"] == CURRENT_PRICE
    assert {s["entity"] for s in plotted(card)} == {PRICE_HORIZON}
    assert plotted(card)[0]["data_generator"].count("p.day_ahead_price * 100") == 1
    assert plotted(card)[-1]["data_generator"].count("p.price * 100") == 1
    assert upstream.calls == []


async def test_card_has_one_area_per_surcharge_in_configured_order(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Day-ahead price, each surcharge in order, then the dynamic tariff line."""
    hass.config_entries.async_update_entry(
        entry, options={"surcharges": [NETWORK, STROMSTEUER, VAT]}
    )
    await setup_entry(hass, entry)

    card = await generated_card(hass, entry)

    assert [(s["name"], s["type"]) for s in plotted(card)] == [
        ("Day-ahead price", "area"),
        ("Network", "area"),
        ("Stromsteuer", "area"),
        ("VAT", "area"),
        ("Dynamic tariff", "line"),
    ]
    assert 'p.surcharges["VAT"]' in plotted(card)[3]["data_generator"]
    assert {s["curve"] for s in plotted(card)} == {"stepline"}
    assert len({s["color"] for s in plotted(card)[:-1]}) == 4


async def test_card_uses_the_entity_ids_of_the_registry(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Renamed entities work: the IDs come from the entry's registry entries."""
    await setup_entry(hass, entry)
    registry = er.async_get(hass)
    registry.async_update_entity(PRICE_HORIZON, new_entity_id="sensor.my_horizon")
    registry.async_update_entity(CURRENT_PRICE, new_entity_id="sensor.my_price")

    card = await generated_card(hass, entry)

    assert next(s for s in card["series"] if s not in plotted(card))["entity"] == (
        "sensor.my_price"
    )
    assert {s["entity"] for s in plotted(card)} == {"sensor.my_horizon"}


async def test_card_plots_the_combined_price_not_a_single_source(
    hass: HomeAssistant,
    sources: dict[DataSource, FakeUpstream],  # noqa: ARG001
) -> None:
    """With every source selected, the card still uses the combined entities."""
    entry = add_entry(hass, *DataSource)
    await setup_entry(hass, entry)
    registry = er.async_get(hass)
    registry.async_update_entity(PRICE_HORIZON, new_entity_id="sensor.combined_horizon")
    registry.async_update_entity(CURRENT_PRICE, new_entity_id="sensor.combined_price")

    card = await generated_card(hass, entry)

    assert next(s for s in card["series"] if s not in plotted(card))["entity"] == (
        "sensor.combined_price"
    )
    assert {s["entity"] for s in plotted(card)} == {"sensor.combined_horizon"}


@pytest.mark.parametrize(
    "name",
    [
        'Netz "Nord": 1\\',
        "O'Brien",
        "Steuer [A] ?? {b}",
        "Zuschlag ä €",
        "a\u2028b",
        "[[[ not code ]]]",
        "- dash: colon # hash",
    ],
)
async def test_special_characters_in_names_give_valid_yaml_and_a_safe_generator(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
    name: str,
) -> None:
    """The name round-trips through YAML and into a JavaScript string literal."""
    hass.config_entries.async_update_entry(
        entry,
        options={"surcharges": [{"name": name, "kind": "fixed", "value": "0.01"}]},
    )
    await setup_entry(hass, entry)

    card = await generated_card(hass, entry)

    series = plotted(card)[1]
    assert series["name"] == name
    literal = re.search(r"p\.surcharges\[(.+)\] \?\? 0\)", series["data_generator"])
    assert literal is not None
    assert json.loads(literal.group(1)) == name
    assert "\u2028" not in series["data_generator"]
    for bound in (card["yaxis"][0]["min"], card["yaxis"][0]["max"]):
        # Only the closing marker may contain "]]]", whatever the name
        assert bound[:-3].count("]]]") == 0
        assert bound.endswith("]]]")


async def test_chart_card_rejects_unknown_foreign_and_unloaded_entries(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """The action is registered without entries and fails like get_prices."""
    foreign = MockConfigEntry(domain="other")
    foreign.add_to_hass(hass)
    await setup_entry(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    assert hass.services.has_service(DOMAIN, "get_chart_card")

    for entry_id, key in (
        (entry.entry_id, "entry_not_loaded"),
        (foreign.entry_id, "entry_not_found"),
        ("missing", "entry_not_found"),
    ):
        with pytest.raises(ServiceValidationError) as error:
            await get_chart_card(hass, config_entry_id=entry_id)
        assert error.value.translation_key == key

    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            DOMAIN, "get_chart_card", {}, blocking=True, return_response=True
        )


async def test_missing_entities_are_reported_instead_of_guessed(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """Without the registry's sensors no card is invented from default IDs."""
    await setup_entry(hass, entry)
    er.async_get(hass).async_remove(CURRENT_PRICE)

    with pytest.raises(ServiceValidationError) as error:
        await get_chart_card(hass, config_entry_id=entry.entry_id)

    assert error.value.translation_key == "chart_entities_not_found"


def test_the_action_is_described_in_services_yaml() -> None:
    """The action and its field are declared like get_prices."""
    path = Path(__file__).parents[1] / "custom_components" / DOMAIN / "services.yaml"

    declared = yaml.safe_load(path.read_text(encoding="utf-8"))

    assert declared["get_chart_card"]["fields"]["config_entry_id"]["required"] is True


def test_get_prices_describes_the_optional_data_source_field() -> None:
    """The field is optional and offers exactly the known data sources."""
    path = Path(__file__).parents[1] / "custom_components" / DOMAIN / "services.yaml"

    field = yaml.safe_load(path.read_text(encoding="utf-8"))["get_prices"]["fields"][
        "data_source"
    ]

    assert field["required"] is False
    assert field["selector"]["select"]["options"] == [s.value for s in DataSource]


async def test_records_use_the_values_effective_at_their_interval_start(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """A levy of 0.07 becomes 0.02 on 2026-12-08: today's records keep 0.07."""
    hass.config_entries.async_update_entry(
        entry,
        options={
            "surcharges": [
                {
                    "name": "Levy",
                    "kind": "fixed",
                    "value": "0.07",
                    "schedule": [{"effective_date": "2026-12-08", "value": "0.02"}],
                }
            ]
        },
    )
    await setup_entry(hass, entry)

    today = await get_prices(hass, config_entry_id=entry.entry_id, day="today")
    tomorrow = await get_prices(hass, config_entry_id=entry.entry_id, day="tomorrow")

    assert {(r["price"], r["surcharges"]["Levy"]) for r in today["intervals"]} == {
        (0.17, 0.07)
    }
    assert {(r["price"], r["surcharges"]["Levy"]) for r in tomorrow["intervals"]} == {
        (0.12, 0.02)
    }


async def test_card_needs_no_regeneration_for_scheduled_values(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,  # noqa: ARG001
) -> None:
    """The card reads each interval's amounts by name, which hold the values then."""
    levy = {"name": "Levy", "kind": "fixed", "value": "0.07"}
    scheduled = {
        **levy,
        "schedule": [{"effective_date": "2026-12-08", "value": "0.02"}],
    }
    hass.config_entries.async_update_entry(entry, options={"surcharges": [levy]})
    await setup_entry(hass, entry)
    card = await get_chart_card(hass, config_entry_id=entry.entry_id)

    hass.config_entries.async_update_entry(entry, options={"surcharges": [scheduled]})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert await get_chart_card(hass, config_entry_id=entry.entry_id) == card
    amounts = [
        record["surcharges"]["Levy"]
        for record in hass.states.get(PRICE_HORIZON).attributes["prices"]
    ]
    assert amounts == [0.07] * 24 + [0.02] * 24
