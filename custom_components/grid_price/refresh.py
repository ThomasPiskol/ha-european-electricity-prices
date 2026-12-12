"""Refresh health vocabulary and retry policy, independent of Home Assistant."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import timedelta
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

if TYPE_CHECKING:
    from datetime import datetime

NORMAL_INTERVAL = timedelta(hours=1)
INCOMPLETE_TOMORROW_INTERVAL = timedelta(minutes=15)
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
    """Backoff that must outlive a coordinator recreated by setup retries."""

    failures: int = 0
    not_before: datetime | None = None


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
