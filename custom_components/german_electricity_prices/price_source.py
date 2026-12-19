"""What every data source provides: an identity, an attribution and its failures."""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from datetime import date

    from .price_models import BiddingZone, PriceSchedule


class DataSource(StrEnum):
    """A publisher of day-ahead prices; declaration order is the source priority."""

    ENTSOE = "entsoe"
    SMARD = "smard"
    ENERGY_CHARTS = "energy_charts"

    @property
    def display_name(self) -> str:
        """Return the publisher's name, the same in every language."""
        return {
            DataSource.ENTSOE: "ENTSO-E",
            DataSource.SMARD: "SMARD",
            DataSource.ENERGY_CHARTS: "Energy-Charts",
        }[self]


SOURCE_PRIORITY: tuple[DataSource, ...] = tuple(DataSource)


class PriceSource(Protocol):
    """Retrieves verified price schedules from one data source."""

    @property
    def data_source(self) -> DataSource:
        """Return which data source this is."""
        ...

    @property
    def attribution(self) -> str:
        """Return the credit its entities must state."""
        ...

    async def async_fetch_day(self, zone: BiddingZone, day: date) -> PriceSchedule:
        """
        Fetch one delivery day, complete or not, from the source.

        Raise a `PriceSourceError`, and nothing else, when the source cannot
        deliver verified prices; never include upstream content or credentials.
        """
        ...


class PriceSourceError(Exception):
    """A safe price retrieval failure, without raw upstream content."""


class PriceRequestError(PriceSourceError):
    """The source rejected the request for a reason other than no data."""


class PriceInvalidDataError(PriceSourceError):
    """The response cannot be interpreted as verified price data."""


class PriceAmbiguousDataError(PriceInvalidDataError):
    """Several series claim conflicting coverage."""


class PriceAuthenticationError(PriceSourceError):
    """The source explicitly rejected the credentials."""


class PriceCommunicationError(PriceSourceError):
    """A timeout or transport failure prevented retrieval."""


class PriceServerError(PriceSourceError):
    """The source returned an upstream server failure."""


class PriceRateLimitError(PriceSourceError):
    """The source requires a backoff before further requests."""

    def __init__(self, retry_after: int) -> None:
        """Carry sanitized retry guidance, in seconds."""
        super().__init__("The data source rate limited the price request")
        self.retry_after = retry_after
