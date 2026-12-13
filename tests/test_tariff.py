"""Verify the dynamic tariff calculation and its stored surcharge options."""

import json
from decimal import Decimal
from typing import Any

import pytest

from custom_components.european_electricity_prices.tariff import (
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
