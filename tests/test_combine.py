"""Verify the combined price schedule at the combine function seam."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import cast

from custom_components.german_electricity_prices.combine import (
    CombinedPriceInterval,
    combine_schedules,
)
from custom_components.german_electricity_prices.price_models import (
    DE_LU,
    PriceInterval,
    PriceSchedule,
    ScheduleStatus,
)
from custom_components.german_electricity_prices.price_source import DataSource

ENTSOE = DataSource.ENTSOE
SMARD = DataSource.SMARD
CHARTS = DataSource.ENERGY_CHARTS

# Berlin delivery days in UTC: winter days last 24 hours, 2027-03-28 only 23
# and 2027-10-31 25.
TODAY = (date(2026, 12, 19), "2026-12-18T23:00", "2026-12-19T23:00")
TOMORROW = (date(2026, 12, 20), "2026-12-19T23:00", "2026-12-20T23:00")
SPRING_FORWARD = (date(2027, 3, 28), "2027-03-27T23:00", "2027-03-28T22:00")
FALL_BACK = (date(2027, 10, 31), "2027-10-30T22:00", "2027-10-31T23:00")


def _at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def _iv(start: str, end: str, price: str) -> PriceInterval:
    return PriceInterval(_at(start), _at(end), Decimal(price))


def _hourly(first: str, price: str, hours: int) -> list[PriceInterval]:
    start = _at(first)
    return [
        PriceInterval(
            start + timedelta(hours=hour),
            start + timedelta(hours=hour + 1),
            Decimal(price),
        )
        for hour in range(hours)
    ]


def _schedule(
    day: tuple[date, str, str], intervals: list[PriceInterval]
) -> PriceSchedule:
    delivery_date, start, end = day
    return PriceSchedule(
        DE_LU,
        delivery_date,
        _at(start),
        _at(end),
        "EUR" if intervals else None,
        ScheduleStatus.PARTIAL if intervals else ScheduleStatus.NO_DATA,
        tuple(intervals),
    )


def _view(schedule: PriceSchedule) -> list[tuple[str, str, str, str]]:
    """Show intervals as (start, end, price, data source) in UTC."""
    return [
        (
            interval.start.strftime("%Y-%m-%dT%H:%M"),
            interval.end.strftime("%Y-%m-%dT%H:%M"),
            str(interval.price),
            cast("CombinedPriceInterval", interval).data_source.value,
        )
        for interval in schedule.intervals
    ]


def test_no_schedules_combine_to_nothing() -> None:
    """Without any interval there is nothing to combine."""
    assert combine_schedules({}) == ()
    assert combine_schedules({ENTSOE: (), SMARD: ()}) == ()


def test_a_single_source_keeps_its_intervals_and_is_recorded() -> None:
    """One source's intervals pass through, each recording that source."""
    combined = combine_schedules(
        {
            SMARD: (
                _schedule(
                    TODAY,
                    [
                        _iv("2026-12-19T10:00", "2026-12-19T11:00", "0.10"),
                        _iv("2026-12-19T11:00", "2026-12-19T12:00", "0.12"),
                    ],
                ),
            )
        }
    )

    (today,) = combined
    assert today.delivery_date == TODAY[0]
    assert (today.start, today.end) == (_at(TODAY[1]), _at(TODAY[2]))
    assert today.currency == "EUR"
    assert _view(today) == [
        ("2026-12-19T10:00", "2026-12-19T11:00", "0.10", "smard"),
        ("2026-12-19T11:00", "2026-12-19T12:00", "0.12", "smard"),
    ]


def test_a_lower_source_supplies_the_instant_higher_sources_miss() -> None:
    """ENTSO-E and SMARD lack 10:00-11:00, so Energy-Charts supplies it."""
    combined = combine_schedules(
        {
            ENTSOE: (
                _schedule(TODAY, [_iv("2026-12-19T09:00", "2026-12-19T10:00", "0.09")]),
            ),
            SMARD: (
                _schedule(TODAY, [_iv("2026-12-19T11:00", "2026-12-19T12:00", "0.11")]),
            ),
            CHARTS: (
                _schedule(
                    TODAY,
                    [
                        _iv("2026-12-19T09:00", "2026-12-19T10:00", "0.91"),
                        _iv("2026-12-19T10:00", "2026-12-19T11:00", "0.10"),
                        _iv("2026-12-19T11:00", "2026-12-19T12:00", "0.92"),
                    ],
                ),
            ),
        }
    )

    (today,) = combined
    assert _view(today) == [
        ("2026-12-19T09:00", "2026-12-19T10:00", "0.09", "entsoe"),
        ("2026-12-19T10:00", "2026-12-19T11:00", "0.10", "energy_charts"),
        ("2026-12-19T11:00", "2026-12-19T12:00", "0.11", "smard"),
    ]


def test_a_lower_interval_is_clipped_to_what_higher_intervals_leave() -> None:
    """Energy-Charts' hour keeps only the quarters SMARD does not cover."""
    combined = combine_schedules(
        {
            SMARD: (
                _schedule(
                    TODAY,
                    [
                        _iv("2026-12-19T10:15", "2026-12-19T10:30", "0.11"),
                        _iv("2026-12-19T11:00", "2026-12-19T11:15", "0.13"),
                        _iv("2026-12-19T11:15", "2026-12-19T11:30", "0.14"),
                        _iv("2026-12-19T11:30", "2026-12-19T11:45", "0.15"),
                    ],
                ),
            ),
            CHARTS: (
                _schedule(
                    TODAY,
                    [
                        _iv("2026-12-19T10:00", "2026-12-19T11:00", "0.10"),
                        _iv("2026-12-19T11:00", "2026-12-19T12:00", "0.12"),
                    ],
                ),
            ),
        }
    )

    (today,) = combined
    assert _view(today) == [
        ("2026-12-19T10:00", "2026-12-19T10:15", "0.10", "energy_charts"),
        ("2026-12-19T10:15", "2026-12-19T10:30", "0.11", "smard"),
        ("2026-12-19T10:30", "2026-12-19T11:00", "0.10", "energy_charts"),
        ("2026-12-19T11:00", "2026-12-19T11:15", "0.13", "smard"),
        ("2026-12-19T11:15", "2026-12-19T11:30", "0.14", "smard"),
        ("2026-12-19T11:30", "2026-12-19T11:45", "0.15", "smard"),
        ("2026-12-19T11:45", "2026-12-19T12:00", "0.12", "energy_charts"),
    ]


def test_smard_nulls_today_and_a_complete_tomorrow_beat_energy_charts() -> None:
    """Today has no SMARD prices, so Energy-Charts' complete day stands."""
    combined = combine_schedules(
        {
            SMARD: (
                _schedule(TODAY, []),
                _schedule(TOMORROW, _hourly("2026-12-19T23:00", "0.05", 24)),
            ),
            CHARTS: (
                _schedule(TODAY, _hourly("2026-12-18T23:00", "0.07", 24)),
                _schedule(TOMORROW, _hourly("2026-12-19T23:00", "0.06", 24)),
            ),
        }
    )

    today, tomorrow = combined
    assert today.status is ScheduleStatus.COMPLETE
    assert {(i.price, i.data_source) for i in today.intervals} == {
        (Decimal("0.07"), CHARTS)
    }
    assert len(today.intervals) == 24
    assert tomorrow.status is ScheduleStatus.COMPLETE
    assert {(i.price, i.data_source) for i in tomorrow.intervals} == {
        (Decimal("0.05"), SMARD)
    }
    assert len(tomorrow.intervals) == 24


def test_tomorrow_is_complete_only_by_combining_two_partial_sources() -> None:
    """SMARD has the first 14 hours of tomorrow, Energy-Charts the last 12."""
    smard = _schedule(TOMORROW, _hourly("2026-12-19T23:00", "0.05", 14))
    charts = _schedule(TOMORROW, _hourly("2026-12-20T11:00", "0.06", 12))

    (tomorrow,) = combine_schedules({SMARD: (smard,), CHARTS: (charts,)})

    assert tomorrow.status is ScheduleStatus.COMPLETE
    assert [(i.start.hour, i.data_source) for i in tomorrow.intervals] == [
        *[(hour, SMARD) for hour in [23, *range(13)]],
        *[(hour, CHARTS) for hour in range(13, 23)],
    ]


def test_gaps_in_every_source_stay_gaps() -> None:
    """Nothing covers 10:00-11:00 and a lower source's price is not reused."""
    combined = combine_schedules(
        {
            SMARD: (
                _schedule(TODAY, [_iv("2026-12-19T09:00", "2026-12-19T10:00", "0.09")]),
            ),
            CHARTS: (
                _schedule(TODAY, [_iv("2026-12-19T11:00", "2026-12-19T12:00", "0.11")]),
                _schedule(TOMORROW, []),
            ),
        }
    )

    today, tomorrow = combined
    assert today.status is ScheduleStatus.PARTIAL
    assert _view(today) == [
        ("2026-12-19T09:00", "2026-12-19T10:00", "0.09", "smard"),
        ("2026-12-19T11:00", "2026-12-19T12:00", "0.11", "energy_charts"),
    ]
    assert tomorrow.status is ScheduleStatus.NO_DATA
    assert tomorrow.currency is None
    assert tomorrow.intervals == ()


def test_the_mapping_order_is_the_source_priority() -> None:
    """Swapping the sources swaps which price wins the same hour."""
    hour = [_iv("2026-12-19T10:00", "2026-12-19T11:00", "0.10")]
    other = [_iv("2026-12-19T10:00", "2026-12-19T11:00", "0.20")]

    (smard_first,) = combine_schedules(
        {SMARD: (_schedule(TODAY, hour),), CHARTS: (_schedule(TODAY, other),)}
    )
    (charts_first,) = combine_schedules(
        {CHARTS: (_schedule(TODAY, other),), SMARD: (_schedule(TODAY, hour),)}
    )

    assert _view(smard_first) == [
        ("2026-12-19T10:00", "2026-12-19T11:00", "0.10", "smard")
    ]
    assert _view(charts_first) == [
        ("2026-12-19T10:00", "2026-12-19T11:00", "0.20", "energy_charts")
    ]


def test_mixed_resolutions_can_complete_a_day() -> None:
    """Quarter-hours cover the first hour, the hourly source the other 23."""
    smard = _schedule(
        TODAY,
        [
            _iv("2026-12-18T23:00", "2026-12-18T23:15", "0.01"),
            _iv("2026-12-18T23:15", "2026-12-18T23:30", "0.02"),
            _iv("2026-12-18T23:30", "2026-12-18T23:45", "0.03"),
            _iv("2026-12-18T23:45", "2026-12-19T00:00", "0.04"),
        ],
    )
    charts = _schedule(TODAY, _hourly("2026-12-18T23:00", "0.07", 24))

    (today,) = combine_schedules({SMARD: (smard,), CHARTS: (charts,)})

    assert today.status is ScheduleStatus.COMPLETE
    assert [i.data_source for i in today.intervals] == [SMARD] * 4 + [CHARTS] * 23
    assert today.intervals[3].price == Decimal("0.04")
    assert today.intervals[4].start == _at("2026-12-19T00:00")


def test_a_spring_forward_day_is_complete_with_23_hours() -> None:
    """A 23-hour delivery day is complete with 23 hourly intervals."""
    smard = _schedule(SPRING_FORWARD, _hourly("2027-03-27T23:00", "0.05", 10))
    charts = _schedule(SPRING_FORWARD, _hourly("2027-03-28T05:00", "0.06", 17))

    (day,) = combine_schedules({SMARD: (smard,), CHARTS: (charts,)})

    assert day.status is ScheduleStatus.COMPLETE
    assert len(day.intervals) == 23
    assert day.intervals[-1].end == _at("2027-03-28T22:00")


def test_a_fall_back_day_needs_all_25_hours() -> None:
    """A 25-hour delivery day with 24 intervals is still partial."""
    full = _hourly("2027-10-30T22:00", "0.05", 25)
    smard = _schedule(FALL_BACK, full[:24])

    (short,) = combine_schedules({SMARD: (smard,)})
    (complete,) = combine_schedules(
        {SMARD: (smard,), CHARTS: (_schedule(FALL_BACK, full[20:]),)}
    )

    assert short.status is ScheduleStatus.PARTIAL
    assert complete.status is ScheduleStatus.COMPLETE
    assert len(complete.intervals) == 25
    assert [i.data_source for i in complete.intervals[-2:]] == [SMARD, CHARTS]
