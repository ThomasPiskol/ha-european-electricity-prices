"""Combine the data sources' price schedules per instant, by source priority."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .price_models import PriceInterval, PriceSchedule, ScheduleStatus

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from datetime import date, datetime

    from .price_source import DataSource


@dataclass(frozen=True, slots=True)
class CombinedPriceInterval(PriceInterval):
    """A price interval that records the data source its price comes from."""

    data_source: DataSource


def _uncovered(
    interval: PriceInterval, covered: Sequence[tuple[datetime, datetime]]
) -> list[tuple[datetime, datetime]]:
    """Return the parts of the interval that no covered span overlaps."""
    parts = [(interval.start, interval.end)]
    for covered_start, covered_end in covered:
        parts = [
            piece
            for start, end in parts
            for piece in (
                (start, min(end, covered_start)),
                (max(start, covered_end), end),
            )
            if piece[0] < piece[1]
        ]
    return parts


def _status(
    day: PriceSchedule, intervals: Sequence[CombinedPriceInterval]
) -> ScheduleStatus:
    if not intervals:
        return ScheduleStatus.NO_DATA
    edges = [day.start, *(i.end for i in intervals)]
    if edges[-1] == day.end and all(
        i.start == edge for i, edge in zip(intervals, edges, strict=False)
    ):
        return ScheduleStatus.COMPLETE
    return ScheduleStatus.PARTIAL


def combine_schedules(
    schedules_by_source: Mapping[DataSource, Sequence[PriceSchedule]],
) -> tuple[PriceSchedule, ...]:
    """
    Combine the sources' schedules, highest source priority first.

    The mapping's iteration order is the source priority. Return one schedule
    per delivery day any source reports, in date order. Its intervals are
    `CombinedPriceInterval`s, and its status says whether they cover the whole
    delivery day, so the schedule works with the `price_stats` queries.
    """
    covered: list[tuple[datetime, datetime]] = []
    taken: list[CombinedPriceInterval] = []
    days: dict[date, PriceSchedule] = {}
    currencies: dict[date, str] = {}
    for source, schedules in schedules_by_source.items():
        spans = []
        for schedule in schedules:
            days.setdefault(schedule.delivery_date, schedule)
            if schedule.currency is not None:
                currencies.setdefault(schedule.delivery_date, schedule.currency)
            for interval in schedule.intervals:
                spans.append((interval.start, interval.end))
                taken.extend(
                    CombinedPriceInterval(start, end, interval.price, source)
                    for start, end in _uncovered(interval, covered)
                )
        covered.extend(spans)
    result = []
    for delivery_date, day in sorted(days.items()):
        intervals = sorted(
            (t for t in taken if day.start <= t.start < day.end),
            key=lambda t: t.start,
        )
        result.append(
            PriceSchedule(
                day.zone,
                delivery_date,
                day.start,
                day.end,
                currencies.get(delivery_date),
                _status(day, intervals),
                tuple(intervals),
            )
        )
    return tuple(result)
