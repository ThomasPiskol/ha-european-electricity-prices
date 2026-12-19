"""Versioned, bounded Home Assistant storage of validated price schedules."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from itertools import pairwise
from typing import TYPE_CHECKING, Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .price_models import (
    DE_LU,
    PriceInterval,
    PriceSchedule,
    ScheduleStatus,
)
from .price_source import DataSource

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

STORAGE_VERSION = 1
PRICE_UNIT = "kWh"
MAX_SCHEDULES = 2
LEGACY_SDAC = "sdac"


class InvalidCacheError(Exception):
    """Stored price data cannot be trusted."""


@dataclass(frozen=True, slots=True)
class CachedPrices:
    """Validated restored data, never a new retrieval."""

    schedules: tuple[PriceSchedule, ...]
    last_successful_refresh: datetime | None


def _relevant_days(now: datetime) -> tuple[date, date]:
    today = now.astimezone(DE_LU.timezone).date()
    return today, today + timedelta(days=1)


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    return (
        datetime.combine(day, time.min, DE_LU.timezone).astimezone(UTC),
        datetime.combine(day + timedelta(days=1), time.min, DE_LU.timezone).astimezone(
            UTC
        ),
    )


def _timestamp(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    if result.utcoffset() is None:
        msg = "Timestamps must be timezone-aware"
        raise InvalidCacheError(msg)
    return result.astimezone(UTC)


def _serialize(schedule: PriceSchedule) -> dict[str, Any]:
    return {
        "zone": schedule.zone.eic,
        "delivery_date": schedule.delivery_date.isoformat(),
        "currency": schedule.currency,
        "unit": PRICE_UNIT,
        "status": schedule.status.value,
        "intervals": [
            [interval.start.isoformat(), interval.end.isoformat(), str(interval.price)]
            for interval in schedule.intervals
        ],
    }


def _deserialize(raw: dict[str, Any]) -> PriceSchedule:
    status = ScheduleStatus(raw["status"])
    currency = raw["currency"]
    if raw["zone"] != DE_LU.eic or raw["unit"] != PRICE_UNIT:
        msg = "Unexpected market identity or unit"
        raise InvalidCacheError(msg)
    if status is ScheduleStatus.NO_DATA:
        if currency is not None:
            msg = "No-data schedules have no currency"
            raise InvalidCacheError(msg)
    elif currency != DE_LU.currency:
        msg = "Invalid currency"
        raise InvalidCacheError(msg)
    day = date.fromisoformat(raw["delivery_date"])
    start, end = _day_bounds(day)
    intervals: list[PriceInterval] = []
    for interval_start, interval_end, price in raw["intervals"]:
        amount = Decimal(price) if isinstance(price, str) else Decimal("NaN")
        if not amount.is_finite():
            msg = "Prices must be finite"
            raise InvalidCacheError(msg)
        intervals.append(
            PriceInterval(_timestamp(interval_start), _timestamp(interval_end), amount)
        )
    if (
        any(i.start >= i.end or i.start < start or i.end > end for i in intervals)
        or any(left.end > right.start for left, right in pairwise(intervals))
        or (status is ScheduleStatus.NO_DATA and intervals)
    ):
        msg = "Intervals are outside the delivery day or overlap"
        raise InvalidCacheError(msg)
    contiguous = (
        bool(intervals)
        and intervals[0].start == start
        and intervals[-1].end == end
        and all(left.end == right.start for left, right in pairwise(intervals))
    )
    if (status is ScheduleStatus.COMPLETE) != contiguous and (
        intervals or status is ScheduleStatus.COMPLETE
    ):
        msg = "Coverage does not match the stored status"
        raise InvalidCacheError(msg)
    return PriceSchedule(DE_LU, day, start, end, currency, status, tuple(intervals))


class PriceCache:
    """Persist the current and next delivery-day schedules of one data source."""

    def __init__(
        self, hass: HomeAssistant, entry_id: str, data_source: DataSource
    ) -> None:
        """Bind the cache to the storage key of the entry and data source."""
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.{data_source.value}"
        )

    async def async_load(self, now: datetime) -> CachedPrices | None:
        """
        Return still-relevant validated data, None if absent or fully expired.

        Raises InvalidCacheError if stored data cannot be trusted.
        """
        try:
            raw = await self._store.async_load()
        except HomeAssistantError, NotImplementedError:
            msg = "Unsupported or unreadable storage"
            raise InvalidCacheError(msg) from None
        # Versions that offered EXAA stored the auction; its prices are outdated
        # rather than untrusted, and absent means SDAC.
        if raw is None or (
            isinstance(raw, dict) and raw.get("auction", LEGACY_SDAC) != LEGACY_SDAC
        ):
            return None
        try:
            if not isinstance(raw, dict) or len(raw["schedules"]) > MAX_SCHEDULES:
                msg = "Unexpected cache layout"
                raise InvalidCacheError(msg)
            last_success = raw["last_successful_refresh"]
            last_successful_refresh = (
                None if last_success is None else _timestamp(last_success)
            )
            if last_successful_refresh is not None and last_successful_refresh > now:
                msg = "Last refresh lies in the future"
                raise InvalidCacheError(msg)
            schedules = [_deserialize(item) for item in raw["schedules"]]
        except (
            KeyError,
            TypeError,
            ValueError,
            InvalidOperation,
            AttributeError,
        ):
            msg = "Malformed cache"
            raise InvalidCacheError(msg) from None
        relevant = _relevant_days(now)
        return CachedPrices(
            tuple(
                schedule
                for schedule in schedules
                if schedule.delivery_date in relevant and schedule.end > now
            ),
            last_successful_refresh,
        )

    async def async_save(
        self,
        schedules: tuple[PriceSchedule, ...],
        last_successful_refresh: datetime | None,
        now: datetime,
    ) -> bool:
        """
        Persist the relevant data and report whether it is really stored.

        Store.async_save only logs write failures, so read the data back.
        """
        relevant = _relevant_days(now)
        payload = {
            "last_successful_refresh": (
                None
                if last_successful_refresh is None
                else last_successful_refresh.isoformat()
            ),
            "schedules": [
                _serialize(schedule)
                for schedule in schedules
                if schedule.delivery_date in relevant
            ],
        }
        try:
            await self._store.async_save(payload)
            return await self._store.async_load() == payload
        except HomeAssistantError, NotImplementedError, OSError:
            return False

    async def async_remove(self) -> None:
        """Delete this cache and any pending write."""
        await self._store.async_remove()


async def async_remove_caches(hass: HomeAssistant, entry_id: str) -> None:
    """Delete everything an entry stored: every source's cache and the legacy one."""
    for data_source in DataSource:
        await PriceCache(hass, entry_id, data_source).async_remove()
    # Before data sources, one cache per entry used the entry's key alone.
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}").async_remove()
