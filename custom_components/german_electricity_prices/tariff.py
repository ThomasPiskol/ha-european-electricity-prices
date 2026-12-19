"""Dynamic tariff calculation, independent of Home Assistant."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Context, Decimal, InvalidOperation
from enum import StrEnum
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Sequence

# Large enough that chained multiplications never round.
_EXACT = Context(prec=1000)

MAX_SURCHARGES = 20
MIN_PERCENTAGE = Decimal(-1)
MAX_PERCENTAGE = Decimal(10)
_PERCENT_SCALE = -2
_REPORTED_PLACES = Decimal("0.000001")


class SurchargeKind(StrEnum):
    """How a surcharge derives its amount."""

    FIXED = "fixed"
    PERCENT_OF_DAY_AHEAD = "percent_of_day_ahead"
    PERCENT_OF_SUBTOTAL = "percent_of_subtotal"


class SurchargeProblem(StrEnum):
    """Why stored surcharge options are rejected."""

    EMPTY_NAME = "empty_name"
    DUPLICATE_NAME = "duplicate_name"
    INVALID_VALUE = "invalid_value"
    PERCENTAGE_OUT_OF_RANGE = "percentage_out_of_range"
    TOO_MANY = "too_many"
    MALFORMED = "malformed"


class SurchargeError(ValueError):
    """Stored surcharge options are invalid; `index` locates the entry."""

    def __init__(self, problem: SurchargeProblem, index: int | None = None) -> None:
        """Record the problem and the zero-based index of the offending entry."""
        super().__init__(problem.value if index is None else f"{problem.value}@{index}")
        self.problem = problem
        self.index = index


@dataclass(frozen=True, slots=True)
class Surcharge:
    """A named charge; amounts are EUR/kWh and percentages are fractions."""

    name: str
    kind: SurchargeKind
    value: Decimal
    absolute: bool = False


@dataclass(frozen=True, slots=True)
class PriceBreakdown:
    """A dynamic tariff split into the day-ahead price and surcharge amounts."""

    day_ahead_price: Decimal
    amounts: tuple[Decimal, ...]
    dynamic_tariff: Decimal


def price_breakdown(
    day_ahead_price: Decimal, surcharges: Sequence[Surcharge]
) -> PriceBreakdown:
    """Apply the surcharges in order, each to the running subtotal."""
    subtotal = day_ahead_price
    amounts: list[Decimal] = []
    for surcharge in surcharges:
        if surcharge.kind is SurchargeKind.FIXED:
            amount = surcharge.value
        else:
            if surcharge.kind is SurchargeKind.PERCENT_OF_SUBTOTAL:
                base = subtotal
            elif surcharge.absolute:
                base = abs(day_ahead_price)
            else:
                base = day_ahead_price
            amount = _EXACT.multiply(base, surcharge.value)
        amounts.append(amount)
        subtotal = _EXACT.add(subtotal, amount)
    return PriceBreakdown(day_ahead_price, tuple(amounts), subtotal)


def reported_price(amount: Decimal) -> float:
    """Round an exact EUR/kWh amount to 6 decimal places for reporting."""
    return float(
        amount.quantize(_REPORTED_PLACES, rounding=ROUND_HALF_UP, context=_EXACT)
    )


def stored_value(entered: Decimal | float | str) -> Decimal:
    """Convert ct/kWh to EUR/kWh, or % to a fraction, exactly."""
    return _EXACT.scaleb(_to_decimal(entered), _PERCENT_SCALE)


def entered_value(stored: Decimal) -> Decimal:
    """Convert EUR/kWh to ct/kWh, or a fraction to %, exactly."""
    return _EXACT.scaleb(stored, -_PERCENT_SCALE)


def surcharges_to_options(surcharges: Sequence[Surcharge]) -> list[dict[str, Any]]:
    """Describe surcharges as the JSON-serializable list kept in entry options."""
    return [
        {
            "name": surcharge.name,
            "kind": surcharge.kind.value,
            "value": str(surcharge.value),
            "absolute": surcharge.absolute,
        }
        for surcharge in surcharges
    ]


def surcharges_from_options(
    options: Sequence[Mapping[str, Any]] | None,
) -> tuple[Surcharge, ...]:
    """Validate stored surcharge options and build the surcharges in order."""
    if not options:
        return ()
    if len(options) > MAX_SURCHARGES:
        raise SurchargeError(SurchargeProblem.TOO_MANY)
    surcharges: list[Surcharge] = []
    names: set[str] = set()
    for index, option in enumerate(options):
        try:
            surcharge = _surcharge_from_option(option)
        except SurchargeError as error:
            raise SurchargeError(error.problem, index) from None
        if (key := surcharge.name.casefold()) in names:
            raise SurchargeError(SurchargeProblem.DUPLICATE_NAME, index)
        names.add(key)
        surcharges.append(surcharge)
    return tuple(surcharges)


def _surcharge_from_option(option: object) -> Surcharge:
    """Build one surcharge, raising errors without an index."""
    if not isinstance(option, Mapping):
        raise SurchargeError(SurchargeProblem.MALFORMED)
    try:
        name = option["name"]
        kind = SurchargeKind(option["kind"])
        raw_value = option["value"]
    except KeyError, ValueError:
        raise SurchargeError(SurchargeProblem.MALFORMED) from None
    absolute = option.get("absolute", False)
    if not isinstance(name, str) or not isinstance(absolute, bool):
        raise SurchargeError(SurchargeProblem.MALFORMED)
    if not (name := name.strip()):
        raise SurchargeError(SurchargeProblem.EMPTY_NAME)
    value = _to_decimal(raw_value)
    if kind is not SurchargeKind.FIXED and not (
        MIN_PERCENTAGE <= value <= MAX_PERCENTAGE
    ):
        raise SurchargeError(SurchargeProblem.PERCENTAGE_OUT_OF_RANGE)
    return Surcharge(
        name, kind, value, absolute and kind is SurchargeKind.PERCENT_OF_DAY_AHEAD
    )


def _to_decimal(value: object) -> Decimal:
    """Convert a stored or entered number exactly, rejecting non-finite values."""
    if isinstance(value, bool) or not isinstance(value, Decimal | float | int | str):
        raise SurchargeError(SurchargeProblem.INVALID_VALUE)
    try:
        number = value if isinstance(value, Decimal) else Decimal(str(value))
    except InvalidOperation:
        raise SurchargeError(SurchargeProblem.INVALID_VALUE) from None
    if not number.is_finite():
        raise SurchargeError(SurchargeProblem.INVALID_VALUE)
    return number
