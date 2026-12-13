"""Verify European Electricity Prices configuration through the flow seam."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

if TYPE_CHECKING:
    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant

from custom_components.european_electricity_prices.const import (
    CONF_AUCTION,
    CONF_SECURITY_TOKEN,
    DOMAIN,
)
from custom_components.european_electricity_prices.price_client import (
    EntsoeAuthenticationError,
    EntsoeRateLimitError,
    EntsoeServerError,
)
from custom_components.european_electricity_prices.price_models import (
    DE_LU,
    Auction,
    PriceSchedule,
    ScheduleStatus,
)

from .conftest import TODAY, TOMORROW, FakeUpstream, advance, day_schedule, setup_entry

PACKAGE = "custom_components.european_electricity_prices"
FETCH = f"{PACKAGE}.config_flow.async_fetch_delivery_days"
SETUP_ENTRY = f"{PACKAGE}.async_setup_entry"

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


def test_domain_is_the_published_identity() -> None:
    """Storage keys, entity IDs and the action all derive from this value."""
    manifest = (
        Path(__file__).parent.parent / PACKAGE.replace(".", "/") / "manifest.json"
    )

    assert DOMAIN == "european_electricity_prices"
    assert json.loads(manifest.read_text(encoding="utf-8"))["domain"] == DOMAIN


@pytest.mark.parametrize(
    "source", [config_entries.SOURCE_USER, config_entries.SOURCE_REAUTH]
)
async def test_server_error_keeps_token_form_open(
    hass: HomeAssistant, entry: MockConfigEntry, source: str
) -> None:
    """Server errors allow retrying setup or replacement credentials."""
    context = {"source": source}
    if source == config_entries.SOURCE_REAUTH:
        context["entry_id"] = entry.entry_id
    result = await hass.config_entries.flow.async_init(DOMAIN, context=context)
    with patch(
        FETCH,
        side_effect=EntsoeServerError("unavailable"),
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
    hass: HomeAssistant, entry: MockConfigEntry, source: str
) -> None:
    """Token forms tell operators where to obtain ENTSO-E API access."""
    context = {"source": source}
    if source == config_entries.SOURCE_REAUTH:
        context["entry_id"] = entry.entry_id
    result = await hass.config_entries.flow.async_init(DOMAIN, context=context)
    assert result["type"] is FlowResultType.FORM
    assert result["description_placeholders"]["transparency_url"] == (
        "https://transparency.entsoe.eu/"
    )


async def test_setup_reuses_the_prices_the_flow_verified(
    hass: HomeAssistant, upstream: FakeUpstream
) -> None:
    """Validation is the only request; setup adopts its result without refetching."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SECURITY_TOKEN: "synthetic-secret"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert sorted(upstream.calls) == [TODAY, TOMORROW]
    status = hass.states.get("sensor.european_electricity_prices_refresh_status")
    assert status.state == "ok"
    price = hass.states.get("sensor.european_electricity_prices_current_price")
    assert price.state != "unavailable"
    entry_id = result["result"].entry_id
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, entry_id), entry_id
    )
    assert device is not None
    assert device.name == "European Electricity Prices"


async def test_valid_no_data_creates_one_de_lu_entry(hass: HomeAssistant) -> None:
    """Valid no-data is a usable flow result, not an authentication failure."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
    )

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
    assert result["title"] == "European Electricity Prices"
    assert result["result"].domain == DOMAIN
    assert result["data"] == {CONF_SECURITY_TOKEN: "synthetic-secret"}
    assert result["options"] == {CONF_AUCTION: "sdac"}


async def test_setup_validates_and_stores_the_selected_auction(
    hass: HomeAssistant,
) -> None:
    """The chosen auction is checked against ENTSO-E before it is stored."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    fetch = AsyncMock(return_value=())
    with (
        patch(FETCH, fetch),
        patch(SETUP_ENTRY, return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_SECURITY_TOKEN: "synthetic-secret", CONF_AUCTION: "exaa"},
        )

    fetch.assert_awaited_once_with(hass, "synthetic-secret", Auction.EXAA)
    assert result["data"] == {CONF_SECURITY_TOKEN: "synthetic-secret"}
    assert result["options"] == {CONF_AUCTION: "exaa"}


async def test_options_change_auction_only_after_validation(
    hass: HomeAssistant,
) -> None:
    """A rejected check keeps the previous auction; a valid one replaces it."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DE_LU.eic,
        data={CONF_SECURITY_TOKEN: "synthetic-secret"},
        options={CONF_AUCTION: "sdac"},
    )
    entry.add_to_hass(hass)
    fetch = AsyncMock(
        side_effect=[
            EntsoeAuthenticationError("rejected"),
            EntsoeServerError("unavailable"),
            (),
        ]
    )
    with (
        patch(FETCH, fetch),
        patch(SETUP_ENTRY, return_value=True),
    ):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_AUCTION: "exaa"}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": "auth"}
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_AUCTION: "exaa"}
        )
        assert result["errors"] == {"base": "connection"}
        assert entry.options == {CONF_AUCTION: "sdac"}

        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_AUCTION: "exaa"}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_AUCTION: "exaa"}
    fetch.assert_awaited_with(hass, "synthetic-secret", Auction.EXAA)


async def test_options_wait_for_active_refresh(
    hass: HomeAssistant, entry: MockConfigEntry, upstream: FakeUpstream
) -> None:
    """Check backoff after the in-flight request finishes, not before."""
    upstream.responses[TOMORROW] = day_schedule(TOMORROW, status=ScheduleStatus.NO_DATA)
    await setup_entry(hass, entry)
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_request(_day: object) -> None:
        started.set()
        await release.wait()
        raise EntsoeRateLimitError(1200)

    options = hass.config_entries.options
    flow = await options.async_init(entry.entry_id)
    with (
        patch.object(upstream, "fetch_day", side_effect=slow_request),
        patch(FETCH) as fetch,
    ):
        refresh = hass.async_create_task(entry.runtime_data.coordinator.async_refresh())
        await asyncio.wait_for(started.wait(), timeout=5)
        validation = hass.async_create_task(
            options.async_configure(flow["flow_id"], {CONF_AUCTION: "exaa"})
        )
        await asyncio.sleep(0)
        release.set()
        await refresh
        result = await validation
        fetch.assert_not_awaited()
        assert result["errors"] == {"base": "rate_limit"}


async def test_options_and_refresh_share_retry_after(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    upstream: FakeUpstream,
    clock: FrozenDateTimeFactory,
) -> None:
    """Neither options nor refresh can bypass the other one's 429."""
    upstream.responses[TOMORROW] = EntsoeRateLimitError(1200)
    await setup_entry(hass, entry)
    upstream.calls.clear()
    upstream.responses[TOMORROW] = day_schedule(TOMORROW)
    options = hass.config_entries.options
    flow = await options.async_init(entry.entry_id)
    selection = {CONF_AUCTION: "exaa"}
    with patch(
        FETCH,
        side_effect=[EntsoeRateLimitError(1200), ()],
    ) as fetch:
        await advance(hass, clock, timedelta(minutes=19))
        result = await options.async_configure(flow["flow_id"], selection)
        assert result["errors"] == {"base": "rate_limit"}
        fetch.assert_not_awaited()

        clock.tick(timedelta(minutes=1))
        result = await options.async_configure(flow["flow_id"], selection)
        assert result["errors"] == {"base": "rate_limit"}
        fetch.assert_awaited_once()
        await advance(hass, clock, timedelta(minutes=19))
        assert upstream.calls == []
        clock.tick(timedelta(minutes=1))
        result = await options.async_configure(flow["flow_id"], selection)
        assert result["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
