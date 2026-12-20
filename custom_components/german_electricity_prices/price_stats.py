"""Pure queries over cached price schedules, independent of Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from operator import attrgetter
from typing import TYPE_CHECKING, Any

from .combine import CombinedPriceInterval
from .price_models import DE_LU, ScheduleStatus
from .tariff import price_breakdown, reported_price

if TYPE_CHECKING:
    from decimal import Decimal

    from .price_models import PriceInterval, PriceSchedule
    from .tariff import Surcharge


@dataclass(frozen=True, slots=True)
class DailyStatistics:
    """Minimum, maximum and duration-weighted mean of a complete delivery day."""

    minimum: Decimal
    maximum: Decimal
    average: Decimal


def current_interval(
    schedules: tuple[PriceSchedule, ...], now: datetime
) -> PriceInterval | None:
    """Return the interval containing the instant, if known."""
    for schedule in schedules:
        for interval in schedule.intervals:
            if interval.start <= now < interval.end:
                return interval
    return None


def next_interval(
    schedules: tuple[PriceSchedule, ...], now: datetime
) -> PriceInterval | None:
    """Return the interval starting exactly where the current one ends."""
    current = current_interval(schedules, now)
    if current is None:
        return None
    return next(
        (
            interval
            for schedule in schedules
            for interval in schedule.intervals
            if interval.start == current.end
        ),
        None,
    )


def _delivery_day(
    schedules: tuple[PriceSchedule, ...], now: datetime, offset: int
) -> PriceSchedule | None:
    day = now.astimezone(DE_LU.timezone).date() + timedelta(days=offset)
    return next((s for s in schedules if s.delivery_date == day), None)


def price_horizon(
    schedules: tuple[PriceSchedule, ...], now: datetime
) -> datetime | None:
    """Return where the uninterrupted coverage that includes the instant ends."""
    current = current_interval(schedules, now)
    if current is None:
        return None
    starts = {i.start: i for s in schedules for i in s.intervals}
    while (following := starts.get(current.end)) is not None:
        current = following
    return current.end


def breakdown_data(
    interval: PriceInterval, surcharges: tuple[Surcharge, ...]
) -> dict[str, Any]:
    """Describe an interval's price breakdown, every amount in EUR/kWh."""
    breakdown = price_breakdown(interval.price, surcharges, interval.start)
    return {
        "price": reported_price(breakdown.dynamic_tariff),
        "day_ahead_price": reported_price(breakdown.day_ahead_price),
        "surcharges": {
            surcharge.name: reported_price(amount)
            for surcharge, amount in zip(surcharges, breakdown.amounts, strict=True)
        },
    }


def interval_data(
    interval: PriceInterval, surcharges: tuple[Surcharge, ...] = ()
) -> dict[str, Any]:
    """
    Describe an interval in the vocabulary of the get_prices action.

    An interval of a combined schedule also names its data source.
    """
    data = {
        "start": interval.start.astimezone(UTC).isoformat(),
        "end": interval.end.astimezone(UTC).isoformat(),
        **breakdown_data(interval, surcharges),
    }
    if isinstance(interval, CombinedPriceInterval):
        data["data_source"] = interval.data_source.value
    return data


def chart_intervals(
    schedules: tuple[PriceSchedule, ...], now: datetime
) -> list[PriceInterval]:
    """Return every cached interval of today's and tomorrow's delivery days."""
    return sorted(
        (
            interval
            for offset in (0, 1)
            if (schedule := _delivery_day(schedules, now, offset)) is not None
            for interval in schedule.intervals
        ),
        key=attrgetter("start"),
    )


def today_statistics(
    schedules: tuple[PriceSchedule, ...],
    now: datetime,
    surcharges: tuple[Surcharge, ...] = (),
) -> DailyStatistics | None:
    """Summarize today's dynamic tariff, or None unless the day is complete."""
    schedule = _delivery_day(schedules, now, 0)
    if schedule is None or schedule.status is not ScheduleStatus.COMPLETE:
        return None
    tariffs = [
        (
            interval.end - interval.start,
            price_breakdown(interval.price, surcharges, interval.start).dynamic_tariff,
        )
        for interval in schedule.intervals
    ]
    total = sum(
        (tariff * (length // timedelta(microseconds=1)) for length, tariff in tariffs),
        start=0,
    )
    duration = (schedule.end - schedule.start) // timedelta(microseconds=1)
    prices = [tariff for _, tariff in tariffs]
    return DailyStatistics(min(prices), max(prices), total / duration)


def tomorrow_is_complete(schedules: tuple[PriceSchedule, ...], now: datetime) -> bool:
    """Whether a complete schedule is known for the next Berlin delivery day."""
    schedule = _delivery_day(schedules, now, 1)
    return schedule is not None and schedule.status is ScheduleStatus.COMPLETE


def next_change(schedules: tuple[PriceSchedule, ...], now: datetime) -> datetime:
    """Return the next instant at which any query above can change its answer."""
    local_today = now.astimezone(DE_LU.timezone).date()
    midnight = datetime.combine(
        local_today + timedelta(days=1), time.min, DE_LU.timezone
    ).astimezone(UTC)
    return min(
        [
            midnight,
            *(
                boundary
                for schedule in schedules
                for interval in schedule.intervals
                for boundary in (interval.start, interval.end)
                if boundary > now
            ),
        ]
    )
