"""Grid Price coordinator."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta
from typing import TYPE_CHECKING

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .price_client import (
    EntsoeAuthenticationError,
    EntsoePriceError,
    EntsoeRateLimitError,
)
from .price_models import DE_LU

if TYPE_CHECKING:
    from .data import GridPriceConfigEntry


# https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
class GridPriceDataUpdateCoordinator(DataUpdateCoordinator):
    """Fetch and share the DE-LU price schedule."""

    config_entry: GridPriceConfigEntry

    async def _async_update_data(self) -> tuple:
        """Fetch today and tomorrow."""
        try:
            now = datetime.now(DE_LU.timezone)
            today = now.date()
            start = datetime.combine(today, time.min, DE_LU.timezone).astimezone(UTC)
            end = datetime.combine(
                today + timedelta(days=2), time.min, DE_LU.timezone
            ).astimezone(UTC)
            return await self.config_entry.runtime_data.client.async_fetch(
                DE_LU, start, end
            )
        except EntsoeAuthenticationError as exception:
            raise ConfigEntryAuthFailed(exception) from exception
        except EntsoeRateLimitError as exception:
            raise UpdateFailed(
                exception,
                retry_after=exception.retry_after,
            ) from exception
        except EntsoePriceError as exception:
            raise UpdateFailed(exception) from exception
