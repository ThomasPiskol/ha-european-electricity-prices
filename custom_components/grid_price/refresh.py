"""Refresh health vocabulary and retry policy, independent of Home Assistant."""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING

from .price_client import (
    EntsoeAmbiguousDataError,
    EntsoeAuthenticationError,
    EntsoeCommunicationError,
    EntsoeInvalidDocumentError,
    EntsoePriceError,
    EntsoeRateLimitError,
    EntsoeServerError,
)
from .price_models import DE_LU, ScheduleStatus

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import date

    from .price_models import Auction, PriceSchedule

POLL_INTERVAL = timedelta(minutes=15)
UNUSABLE_RETRY_INTERVAL = timedelta(hours=1)
PUBLICATION_DELAY = timedelta(hours=1)
MAX_PUBLICATION_JITTER = timedelta(minutes=5)
BACKOFF_START = timedelta(minutes=1)
BACKOFF_CAP = timedelta(hours=1)
MAX_JITTER = 0.1


class RefreshStatus(StrEnum):
    """Outcome of the latest refresh across every requested delivery day."""

    OK = "ok"
    PENDING = "pending"
    ERROR = "error"


class ErrorCategory(StrEnum):
    """Safe failure categories, without upstream content."""

    AUTHENTICATION = "authentication"
    RATE_LIMIT = "rate_limit"
    COMMUNICATION = "communication"
    SERVER = "server"
    INVALID_DATA = "invalid_data"
    AMBIGUOUS_DATA = "ambiguous_data"
    REQUEST_REJECTED = "request_rejected"
    STORAGE = "storage"


# The most actionable failure of a refresh decides its category and retry.
_PRIORITY = (
    ErrorCategory.AUTHENTICATION,
    ErrorCategory.RATE_LIMIT,
    ErrorCategory.COMMUNICATION,
    ErrorCategory.SERVER,
    ErrorCategory.AMBIGUOUS_DATA,
    ErrorCategory.INVALID_DATA,
    ErrorCategory.REQUEST_REJECTED,
)
_TRANSIENT = (ErrorCategory.COMMUNICATION, ErrorCategory.SERVER)


@dataclass(slots=True)
class RetryState:
    """Entry-wide request coordination that survives coordinator reloads."""

    failures: int = 0
    not_before: datetime | None = None
    rate_limited: bool = False
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def defer_rate_limit(self, now: datetime, error: EntsoeRateLimitError) -> datetime:
        """Honor the upstream delay for both refresh and auction validation."""
        self.not_before = now + timedelta(seconds=error.retry_after)
        self.rate_limited = True
        return self.not_before


# Most specific types first: ambiguous data is a kind of invalid data.
_CLASSIFICATION = (
    (EntsoeAuthenticationError, ErrorCategory.AUTHENTICATION),
    (EntsoeRateLimitError, ErrorCategory.RATE_LIMIT),
    (EntsoeCommunicationError, ErrorCategory.COMMUNICATION),
    (EntsoeServerError, ErrorCategory.SERVER),
    (EntsoeAmbiguousDataError, ErrorCategory.AMBIGUOUS_DATA),
    (EntsoeInvalidDocumentError, ErrorCategory.INVALID_DATA),
)


def classify(error: EntsoePriceError) -> ErrorCategory:
    """Map a client failure to its safe health category."""
    return next(
        (
            category
            for error_type, category in _CLASSIFICATION
            if isinstance(error, error_type)
        ),
        ErrorCategory.REQUEST_REJECTED,
    )


def worst_failure(errors: list[EntsoePriceError]) -> EntsoePriceError:
    """Pick the failure that decides category and retry timing."""
    return min(errors, key=lambda error: _PRIORITY.index(classify(error)))


def is_transient(category: ErrorCategory) -> bool:
    """Whether a retry with exponential backoff may succeed."""
    return category in _TRANSIENT


def backoff_delay(failures: int) -> timedelta:
    """Return a jittered exponential delay: one minute doubling up to one hour."""
    # Seven doublings already exceed the cap; clamping avoids timedelta overflow.
    base = min(BACKOFF_START * 2 ** min(max(failures - 1, 0), 7), BACKOFF_CAP)
    jitter = random.uniform(0, MAX_JITTER)  # noqa: S311 -- Scheduling jitter only.
    return min(base * (1 + jitter), BACKOFF_CAP)


def expected_publication(auction: Auction, day: date) -> datetime:
    """Return when the auction's prices for a delivery day are normally published."""
    closure = datetime.combine(
        day - timedelta(days=1), auction.gate_closure, DE_LU.timezone
    )
    return (closure + PUBLICATION_DELAY).astimezone(UTC)


def _is_complete(schedules: Mapping[date, PriceSchedule], day: date) -> bool:
    schedule = schedules.get(day)
    return schedule is not None and schedule.status is ScheduleStatus.COMPLETE


def days_to_request(
    schedules: Mapping[date, PriceSchedule],
    now: datetime,
    auction: Auction,
    *,
    pending_verification: set[date],
) -> tuple[date, ...]:
    """Return the delivery days worth requesting; complete days are final."""
    today = now.astimezone(DE_LU.timezone).date()
    tomorrow = today + timedelta(days=1)
    published = now >= expected_publication(auction, tomorrow)
    return tuple(
        day
        for day in ((today, tomorrow) if published else (today,))
        if day in pending_verification or not _is_complete(schedules, day)
    )


def next_refresh(
    schedules: Mapping[date, PriceSchedule], now: datetime, auction: Auction
) -> datetime:
    """Return when to refresh next: poll missing days, else await publication."""
    today = now.astimezone(DE_LU.timezone).date()
    tomorrow = today + timedelta(days=1)
    if not _is_complete(schedules, today):
        return now + POLL_INTERVAL
    if _is_complete(schedules, tomorrow):
        anchor = expected_publication(auction, tomorrow + timedelta(days=1))
    else:
        anchor = expected_publication(auction, tomorrow)
        if now >= anchor:
            return now + POLL_INTERVAL
    # Jitter keeps installations from requesting at the same instant.
    jitter = random.uniform(0, MAX_PUBLICATION_JITTER.total_seconds())  # noqa: S311
    return anchor + timedelta(seconds=jitter)
