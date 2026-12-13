"""Verify the cached-schedule response action through Home Assistant."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest
import voluptuous as vol
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.european_electricity_prices.const import DOMAIN
from custom_components.european_electricity_prices.price_client import (
    EntsoeCommunicationError,
)
from custom_components.european_electricity_prices.price_models import ScheduleStatus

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
        "refresh_status": "ok",
        "last_successful_refresh": START.isoformat(),
        "error_category": None,
    }
    intervals = response["intervals"]
    assert len(intervals) == 24
    assert intervals[0] == {
        "start": "2026-12-06T23:00:00+00:00",
        "end": "2026-12-07T00:00:00+00:00",
        "price": -0.05,
        "day_ahead_price": -0.05,
        "surcharges": {},
    }
    assert intervals[-1]["end"] == "2026-12-07T23:00:00+00:00"
    assert [i["start"] for i in intervals] == sorted(i["start"] for i in intervals)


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
    assert response["refresh_status"] == "ok"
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
    upstream.fail_all(EntsoeCommunicationError("offline"))
    await setup_entry(hass, entry)

    response = await get_prices(hass, config_entry_id=entry.entry_id, day="today")

    assert response["status"] == "complete"
    assert len(response["intervals"]) == 24
    assert response["refresh_status"] == "error"
    assert response["error_category"] == "communication"
    assert response["last_successful_refresh"] == START.isoformat()


async def test_failed_day_without_snapshot_raises_while_the_other_is_served(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
) -> None:
    """A day that could not be retrieved is an error, not an empty schedule."""
    upstream.responses[TOMORROW] = EntsoeCommunicationError("offline")
    await setup_entry(hass, entry)

    today = await get_prices(hass, config_entry_id=entry.entry_id, day="today")
    assert today["refresh_status"] == "error"
    assert today["last_successful_refresh"] is None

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
