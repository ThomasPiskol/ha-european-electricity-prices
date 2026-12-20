"""Verify the dynamic tariff calculation and its stored surcharge options."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest

from custom_components.german_electricity_prices.tariff import (
    ScheduledValue,
    Surcharge,
    SurchargeError,
    SurchargeKind,
    SurchargeProblem,
    entered_value,
    price_breakdown,
    stored_value,
    surcharges_from_options,
    surcharges_to_options,
)


def _fixed(name: str, eur_per_kwh: str) -> Surcharge:
    return Surcharge(name, SurchargeKind.FIXED, Decimal(eur_per_kwh))


def _vat(percent_as_fraction: str) -> Surcharge:
    return Surcharge(
        "VAT", SurchargeKind.PERCENT_OF_SUBTOTAL, Decimal(percent_as_fraction)
    )


def test_fixed_amounts_and_vat_are_exact() -> None:
    """Day-ahead 0.0841 EUR/kWh, +12 ct, +2.05 ct and 19 % VAT."""
    breakdown = price_breakdown(
        Decimal("0.0841"),
        (_fixed("Network", "0.12"), _fixed("Stromsteuer", "0.0205"), _vat("0.19")),
    )

    assert breakdown.day_ahead_price == Decimal("0.0841")
    assert breakdown.amounts == (
        Decimal("0.12"),
        Decimal("0.0205"),
        Decimal("0.042674"),
    )
    assert breakdown.dynamic_tariff == Decimal("0.267274")


def test_order_changes_a_percentage_of_the_subtotal() -> None:
    """10 % of the subtotal before versus after a +0.10 fixed amount."""
    day_ahead = Decimal("0.20")
    fee = _fixed("Fee", "0.10")
    tenth = Surcharge("Markup", SurchargeKind.PERCENT_OF_SUBTOTAL, Decimal("0.1"))

    before = price_breakdown(day_ahead, (tenth, fee))
    after = price_breakdown(day_ahead, (fee, tenth))

    assert before.amounts == (Decimal("0.02"), Decimal("0.10"))
    assert before.dynamic_tariff == Decimal("0.32")
    assert after.amounts == (Decimal("0.10"), Decimal("0.03"))
    assert after.dynamic_tariff == Decimal("0.33")


def test_percentage_of_day_ahead_keeps_the_sign_unless_absolute() -> None:
    """3 % of a -0.10 day-ahead price is -0.003, or +0.003 with the option."""
    signed = Surcharge("Markup", SurchargeKind.PERCENT_OF_DAY_AHEAD, Decimal("0.03"))
    absolute = Surcharge(
        "Markup", SurchargeKind.PERCENT_OF_DAY_AHEAD, Decimal("0.03"), absolute=True
    )

    assert price_breakdown(Decimal("-0.10"), (signed,)).amounts == (Decimal("-0.003"),)
    assert price_breakdown(Decimal("-0.10"), (absolute,)).amounts == (Decimal("0.003"),)


def test_vat_on_a_negative_subtotal_is_negative_and_amounts_sum_exactly() -> None:
    """-0.10 day-ahead, +0.04 fixed, 19 % VAT: subtotal -0.06, VAT -0.0114."""
    breakdown = price_breakdown(Decimal("-0.10"), (_fixed("Fee", "0.04"), _vat("0.19")))

    assert breakdown.amounts == (Decimal("0.04"), Decimal("-0.0114"))
    assert breakdown.dynamic_tariff == Decimal("-0.0714")
    assert breakdown.day_ahead_price + sum(breakdown.amounts) == (
        breakdown.dynamic_tariff
    )


def test_without_surcharges_the_tariff_is_the_day_ahead_price() -> None:
    """No surcharges leave the price untouched and the amounts empty."""
    breakdown = price_breakdown(Decimal("0.0841"), ())

    assert breakdown.amounts == ()
    assert breakdown.dynamic_tariff == Decimal("0.0841")


STORED_OPTIONS: list[dict[str, Any]] = [
    {"name": "Network", "kind": "fixed", "value": "0.12", "absolute": False},
    {
        "name": "Markup",
        "kind": "percent_of_day_ahead",
        "value": "0.03",
        "absolute": True,
    },
    {"name": "VAT", "kind": "percent_of_subtotal", "value": "0.19", "absolute": False},
]


def test_stored_options_load_in_configured_order() -> None:
    """The stored list becomes surcharges with exact Decimal values."""
    assert surcharges_from_options(STORED_OPTIONS) == (
        Surcharge("Network", SurchargeKind.FIXED, Decimal("0.12")),
        Surcharge(
            "Markup", SurchargeKind.PERCENT_OF_DAY_AHEAD, Decimal("0.03"), absolute=True
        ),
        Surcharge("VAT", SurchargeKind.PERCENT_OF_SUBTOTAL, Decimal("0.19")),
    )


def test_missing_options_mean_no_surcharges() -> None:
    """A missing list is not an error."""
    assert surcharges_from_options(None) == ()


def test_surcharges_round_trip_exactly_through_json() -> None:
    """Stored → loaded → stored survives JSON unchanged, values included."""
    surcharges = surcharges_from_options(STORED_OPTIONS)

    stored = json.loads(json.dumps(surcharges_to_options(surcharges)))

    assert stored == STORED_OPTIONS
    assert surcharges_from_options(stored) == surcharges


def test_entered_units_convert_once_to_exact_stored_values() -> None:
    """2.05 ct/kWh is stored as 0.0205 EUR/kWh and 19 % as 0.19, and back."""
    assert stored_value("2.05") == Decimal("0.0205")
    assert stored_value(19.0) == Decimal("0.19")
    assert entered_value(Decimal("0.0205")) == Decimal("2.05")
    assert entered_value(Decimal("0.03")) == Decimal(3)


def _option(name: str = "Fee", kind: str = "fixed", value: Any = "0.01") -> dict:
    return {"name": name, "kind": kind, "value": value, "absolute": False}


@pytest.mark.parametrize(
    ("options", "problem", "index"),
    [
        ([_option(name="")], SurchargeProblem.EMPTY_NAME, 0),
        ([_option(name="   ")], SurchargeProblem.EMPTY_NAME, 0),
        (
            [_option(name="Fee"), _option(name="VAT"), _option(name="fEE")],
            SurchargeProblem.DUPLICATE_NAME,
            2,
        ),
        ([_option(value="NaN")], SurchargeProblem.INVALID_VALUE, 0),
        ([_option(value="Infinity")], SurchargeProblem.INVALID_VALUE, 0),
        ([_option(value=float("inf"))], SurchargeProblem.INVALID_VALUE, 0),
        ([_option(value="twelve")], SurchargeProblem.INVALID_VALUE, 0),
        (
            [_option(kind="percent_of_subtotal", value="-1.01")],
            SurchargeProblem.PERCENTAGE_OUT_OF_RANGE,
            0,
        ),
        (
            [_option(kind="percent_of_day_ahead", value="10.01")],
            SurchargeProblem.PERCENTAGE_OUT_OF_RANGE,
            0,
        ),
        (
            [_option(name=f"Fee {n}") for n in range(21)],
            SurchargeProblem.TOO_MANY,
            None,
        ),
        ([_option(kind="per_month")], SurchargeProblem.MALFORMED, 0),
        (["fee"], SurchargeProblem.MALFORMED, 0),
    ],
)
def test_invalid_stored_options_are_rejected_with_a_distinct_reason(
    options: list, problem: SurchargeProblem, index: int | None
) -> None:
    """Each validation rule reports its own reason and the offending entry."""
    with pytest.raises(SurchargeError) as error:
        surcharges_from_options(options)

    assert error.value.problem is problem
    assert error.value.index == index


def test_percentages_at_the_limits_and_twenty_surcharges_are_accepted() -> None:
    """-100 %, +1000 % and exactly 20 surcharges are valid."""
    limits = [
        _option(name="Low", kind="percent_of_subtotal", value="-1"),
        _option(name="High", kind="percent_of_day_ahead", value="10"),
    ]
    twenty = [_option(name=f"Fee {n}") for n in range(20)]

    assert len(surcharges_from_options(limits)) == 2
    assert len(surcharges_from_options(twenty)) == 20


def _scheduled(*pairs: tuple[str, str], base: str = "0.10") -> Surcharge:
    return Surcharge(
        "Levy",
        SurchargeKind.FIXED,
        Decimal(base),
        schedule=tuple(
            ScheduledValue(date.fromisoformat(day), Decimal(value))
            for day, value in pairs
        ),
    )


def _levy_at(surcharge: Surcharge, instant: datetime) -> Decimal:
    return price_breakdown(Decimal("0.05"), (surcharge,), instant).amounts[0]


def test_value_in_effect_changes_at_each_effective_date() -> None:
    """Base before the first date, then the latest scheduled value on or before."""
    levy = _scheduled(("2027-01-01", "0.20"), ("2027-04-01", "0.00"))

    before = datetime(2026, 12, 31, 22, 45, tzinfo=UTC)  # 23:45 in Berlin
    first = datetime(2026, 12, 31, 23, 0, tzinfo=UTC)  # 00:00 on 2027-01-01
    between = datetime(2027, 3, 31, 21, 45, tzinfo=UTC)  # 23:45 CEST on 03-31
    second = datetime(2027, 3, 31, 22, 0, tzinfo=UTC)  # 00:00 CEST on 04-01

    assert _levy_at(levy, before) == Decimal("0.10")
    assert _levy_at(levy, first) == Decimal("0.20")
    assert _levy_at(levy, between) == Decimal("0.20")
    assert _levy_at(levy, second) == Decimal(0)


def test_effective_date_starts_at_berlin_midnight_on_daylight_saving_days() -> None:
    """The spring and autumn transition days still begin at 00:00 Berlin time."""
    spring = _scheduled(("2027-03-28", "0.20"))  # clocks go forward at 02:00
    autumn = _scheduled(("2026-10-25", "0.20"))  # clocks go back at 03:00

    assert _levy_at(spring, datetime(2027, 3, 27, 22, 59, tzinfo=UTC)) == Decimal(
        "0.10"
    )
    assert _levy_at(spring, datetime(2027, 3, 27, 23, 0, tzinfo=UTC)) == Decimal("0.20")
    assert _levy_at(autumn, datetime(2026, 10, 24, 21, 59, tzinfo=UTC)) == Decimal(
        "0.10"
    )
    assert _levy_at(autumn, datetime(2026, 10, 24, 22, 0, tzinfo=UTC)) == Decimal(
        "0.20"
    )


def test_scheduled_value_applies_to_the_kinds_percentages() -> None:
    """A scheduled percentage is applied to the subtotal like the base value."""
    vat = Surcharge(
        "VAT",
        SurchargeKind.PERCENT_OF_SUBTOTAL,
        Decimal("0.19"),
        schedule=(ScheduledValue(date(2027, 1, 1), Decimal("0.07")),),
    )
    fee = _fixed("Fee", "0.05")

    old = price_breakdown(
        Decimal("0.05"), (fee, vat), datetime(2026, 12, 31, tzinfo=UTC)
    )
    new = price_breakdown(
        Decimal("0.05"), (fee, vat), datetime(2027, 1, 1, 12, tzinfo=UTC)
    )

    assert old.dynamic_tariff == Decimal("0.119")
    assert new.dynamic_tariff == Decimal("0.107")


def test_options_round_trip_with_scheduled_values_sorted_by_date() -> None:
    """Scheduled values are written sorted; surcharges without any write none."""
    stored = [
        {
            "name": "Levy",
            "kind": "fixed",
            "value": "0.1",
            "absolute": False,
            "schedule": [
                {"effective_date": "2028-01-01", "value": "0"},
                {"effective_date": "2027-01-01", "value": "0.2"},
            ],
        },
        _option(name="Fee"),
    ]

    surcharges = surcharges_from_options(stored)
    written = json.loads(json.dumps(surcharges_to_options(surcharges)))

    assert [s.effective_date for s in surcharges[0].schedule] == [
        date(2027, 1, 1),
        date(2028, 1, 1),
    ]
    assert [item["effective_date"] for item in written[0]["schedule"]] == [
        "2027-01-01",
        "2028-01-01",
    ]
    assert written[0]["value"] == "0.1"
    assert "schedule" not in written[1]
    assert surcharges_from_options(written) == surcharges


def test_empty_schedule_behaves_like_no_schedule() -> None:
    """An empty list and a missing key give the same surcharge."""
    assert surcharges_from_options(
        [{**_option(), "schedule": []}]
    ) == surcharges_from_options([_option()])


def _with_schedule(*items: Any, kind: str = "fixed", value: str = "0.01") -> list:
    return [{**_option(kind=kind, value=value), "schedule": list(items)}]


def _item(day: Any = "2027-01-01", value: Any = "0.02") -> dict:
    return {"effective_date": day, "value": value}


@pytest.mark.parametrize(
    ("options", "problem"),
    [
        (
            _with_schedule(_item("2027-01-01"), _item("2027-01-01", "0.03")),
            SurchargeProblem.DUPLICATE_EFFECTIVE_DATE,
        ),
        (
            _with_schedule(*(_item(f"2027-01-{n:02d}") for n in range(1, 12))),
            SurchargeProblem.TOO_MANY_SCHEDULED_VALUES,
        ),
        (
            _with_schedule(_item("2027-02-30")),
            SurchargeProblem.INVALID_EFFECTIVE_DATE,
        ),
        (
            _with_schedule(_item("01.01.2027")),
            SurchargeProblem.INVALID_EFFECTIVE_DATE,
        ),
        (_with_schedule(_item(20270101)), SurchargeProblem.INVALID_EFFECTIVE_DATE),
        (_with_schedule(_item(value="lots")), SurchargeProblem.INVALID_VALUE),
        (
            _with_schedule(_item(value="10.01"), kind="percent_of_subtotal"),
            SurchargeProblem.PERCENTAGE_OUT_OF_RANGE,
        ),
        (
            _with_schedule(_item(value="-1.01"), kind="percent_of_day_ahead"),
            SurchargeProblem.PERCENTAGE_OUT_OF_RANGE,
        ),
    ],
)
def test_invalid_scheduled_values_are_rejected_with_the_surcharge_index(
    options: list, problem: SurchargeProblem
) -> None:
    """Each rule reports its own reason and the index of the surcharge."""
    with pytest.raises(SurchargeError) as error:
        surcharges_from_options([_option(name="First"), *options])

    assert error.value.problem is problem
    assert error.value.index == 1


def test_ten_scheduled_values_and_limit_percentages_are_accepted() -> None:
    """Exactly 10 scheduled values and the -100 % and 1000 % limits are valid."""
    ten = _with_schedule(*(_item(f"2027-01-{n:02d}") for n in range(1, 11)))
    limits = _with_schedule(
        _item("2027-01-01", "-1"), _item("2027-02-01", "10"), kind="percent_of_subtotal"
    )

    assert len(surcharges_from_options(ten)[0].schedule) == 10
    assert len(surcharges_from_options(limits)[0].schedule) == 2
