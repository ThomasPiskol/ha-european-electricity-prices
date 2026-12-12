"""Verify Grid Price configuration through the Home Assistant flow seam."""

from datetime import UTC, datetime
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

from custom_components.grid_price.const import (
    CONF_AUCTION,
    CONF_SECURITY_TOKEN,
    DOMAIN,
)
from custom_components.grid_price.price_client import EntsoeAuthenticationError
from custom_components.grid_price.price_models import (
    DE_LU,
    Auction,
    PriceSchedule,
    ScheduleStatus,
)

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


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
        patch(
            "custom_components.grid_price.config_flow.async_fetch_delivery_days",
            return_value=(schedule,),
        ),
        patch(
            "custom_components.grid_price.async_setup_entry",
            return_value=True,
        ),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_SECURITY_TOKEN: "synthetic-secret"},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "DE-LU day-ahead prices"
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
        patch(
            "custom_components.grid_price.config_flow.async_fetch_delivery_days",
            fetch,
        ),
        patch("custom_components.grid_price.async_setup_entry", return_value=True),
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
    fetch = AsyncMock(side_effect=[EntsoeAuthenticationError("rejected"), ()])
    with (
        patch(
            "custom_components.grid_price.config_flow.async_fetch_delivery_days",
            fetch,
        ),
        patch("custom_components.grid_price.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_AUCTION: "exaa"}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": "auth"}
        assert entry.options == {CONF_AUCTION: "sdac"}

        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_AUCTION: "exaa"}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_AUCTION: "exaa"}
    fetch.assert_awaited_with(hass, "synthetic-secret", Auction.EXAA)
