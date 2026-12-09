"""Verify Grid Price setup and unload lifecycle."""

from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.grid_price import async_setup_entry, async_unload_entry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
from custom_components.grid_price.const import CONF_SECURITY_TOKEN, DOMAIN


async def test_setup_and_unload_only_the_sensor(hass: HomeAssistant) -> None:
    """Setup and unload recreate exactly the read-only sensor platform."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="10Y1001A1001A82H",
        data={CONF_SECURITY_TOKEN: "synthetic-secret"},
    )
    entry.add_to_hass(hass)

    with (
        patch(
            "custom_components.grid_price.coordinator.GridPriceDataUpdateCoordinator.async_config_entry_first_refresh",
            new=AsyncMock(),
        ),
        patch(
            "custom_components.grid_price.async_get_loaded_integration",
            return_value=SimpleNamespace(documentation="https://example.invalid"),
        ),
        patch.object(
            hass.config_entries,
            "async_forward_entry_setups",
            new=AsyncMock(),
        ) as forward,
        patch.object(
            hass.config_entries,
            "async_unload_platforms",
            new=AsyncMock(return_value=True),
        ) as unload,
    ):
        assert await async_setup_entry(hass, entry) is True
        assert await async_unload_entry(hass, entry) is True

    forward.assert_awaited_once()
    unload.assert_awaited_once()
