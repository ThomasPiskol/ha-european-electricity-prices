"""Dynamic tariff calculation, independent of Home Assistant."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Context, Decimal, InvalidOperation
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from .price_models import DE_LU

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import datetime

# Large enough that chained multiplications never round.
_EXACT = Context(prec=1000)

MAX_SURCHARGES = 20
MAX_SCHEDULED_VALUES = 10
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
    DUPLICATE_EFFECTIVE_DATE = "duplicate_effective_date"
    INVALID_EFFECTIVE_DATE = "invalid_effective_date"
    KIND_CHANGED_WITH_SCHEDULE = "kind_changed_with_schedule"
    TOO_MANY_SCHEDULED_VALUES = "too_many_scheduled_values"
    MALFORMED = "malformed"


class SurchargeError(ValueError):
    """
    Stored surcharge options are invalid.

    `index` locates the surcharge, and `effective_date` the scheduled value when
    the problem concerns one.
    """

    def __init__(
        self,
        problem: SurchargeProblem,
        index: int | None = None,
        effective_date: date | None = None,
    ) -> None:
        """Record the problem and where it was found."""
        super().__init__(problem.value if index is None else f"{problem.value}@{index}")
        self.problem = problem
        self.index = index
        self.effective_date = effective_date


@dataclass(frozen=True, slots=True)
class ScheduledValue:
    """A value that replaces the base value from its effective date on."""

    effective_date: date
    value: Decimal


@dataclass(frozen=True, slots=True)
class Surcharge:
    """
    A named charge; amounts are EUR/kWh and percentages are fractions.

    `value` is the base value. The scheduled values, sorted by effective date,
    take over from their effective dates on.
    """

    name: str
    kind: SurchargeKind
    value: Decimal
    absolute: bool = False
    schedule: tuple[ScheduledValue, ...] = ()

    def value_at(self, instant: datetime) -> Decimal:
        """Return the value in effect at the instant; days start at Berlin midnight."""
        day = instant.astimezone(DE_LU.timezone).date()
        effective = self.value
        for scheduled in self.schedule:
            if scheduled.effective_date > day:
                break
            effective = scheduled.value
        return effective


@dataclass(frozen=True, slots=True)
class PriceBreakdown:
    """A dynamic tariff split into the day-ahead price and surcharge amounts."""

    day_ahead_price: Decimal
    amounts: tuple[Decimal, ...]
    dynamic_tariff: Decimal


def price_breakdown(
    day_ahead_price: Decimal,
    surcharges: Sequence[Surcharge],
    at: datetime | None = None,
) -> PriceBreakdown:
    """
    Apply the surcharges in order, each to the running subtotal.

    Pass the start of the price interval as `at` so that scheduled values apply;
    without it every surcharge uses its base value.
    """
    subtotal = day_ahead_price
    amounts: list[Decimal] = []
    for surcharge in surcharges:
        value = surcharge.value if at is None else surcharge.value_at(at)
        if surcharge.kind is SurchargeKind.FIXED:
            amount = value
        else:
            if surcharge.kind is SurchargeKind.PERCENT_OF_SUBTOTAL:
                base = subtotal
            elif surcharge.absolute:
                base = abs(day_ahead_price)
            else:
                base = day_ahead_price
            amount = _EXACT.multiply(base, value)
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


def check_kind_changes(
    stored: Sequence[Surcharge], submitted: Sequence[Surcharge]
) -> None:
    """
    Reject a changed kind while the submitted surcharge has scheduled values.

    A surcharge is identified by its name, ignoring case, because it has no other
    stable identity. A renamed surcharge therefore counts as a new one, and one
    deleted and recreated under the same name counts as the same one.
    """
    kinds = {surcharge.name.casefold(): surcharge.kind for surcharge in stored}
    for index, surcharge in enumerate(submitted):
        previous = kinds.get(surcharge.name.casefold())
        if surcharge.schedule and previous not in (None, surcharge.kind):
            raise SurchargeError(SurchargeProblem.KIND_CHANGED_WITH_SCHEDULE, index)


def surcharges_to_options(surcharges: Sequence[Surcharge]) -> list[dict[str, Any]]:
    """Describe surcharges as the JSON-serializable list kept in entry options."""
    return [_surcharge_to_option(surcharge) for surcharge in surcharges]


def _surcharge_to_option(surcharge: Surcharge) -> dict[str, Any]:
    option: dict[str, Any] = {
        "name": surcharge.name,
        "kind": surcharge.kind.value,
        "value": str(surcharge.value),
        "absolute": surcharge.absolute,
    }
    if surcharge.schedule:
        option["schedule"] = [
            {
                "effective_date": scheduled.effective_date.isoformat(),
                "value": str(scheduled.value),
            }
            for scheduled in sorted(
                surcharge.schedule, key=lambda scheduled: scheduled.effective_date
            )
        ]
    return option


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
            raise SurchargeError(error.problem, index, error.effective_date) from None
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
    value = _checked_value(kind, raw_value)
    schedule = _schedule_from_option(kind, option.get("schedule"))
    return Surcharge(
        name,
        kind,
        value,
        absolute and kind is SurchargeKind.PERCENT_OF_DAY_AHEAD,
        schedule,
    )


def _checked_value(kind: SurchargeKind, raw_value: object) -> Decimal:
    """Convert a stored value and keep a percentage within its limits."""
    value = _to_decimal(raw_value)
    if kind is not SurchargeKind.FIXED and not (
        MIN_PERCENTAGE <= value <= MAX_PERCENTAGE
    ):
        raise SurchargeError(SurchargeProblem.PERCENTAGE_OUT_OF_RANGE)
    return value


def _schedule_from_option(
    kind: SurchargeKind, option: object
) -> tuple[ScheduledValue, ...]:
    """Validate stored scheduled values and sort them by effective date."""
    if option is None:
        return ()
    if not isinstance(option, list):
        raise SurchargeError(SurchargeProblem.MALFORMED)
    if len(option) > MAX_SCHEDULED_VALUES:
        raise SurchargeError(SurchargeProblem.TOO_MANY_SCHEDULED_VALUES)
    scheduled_values: dict[date, ScheduledValue] = {}
    for item in option:
        if not isinstance(item, Mapping) or not {"effective_date", "value"} <= set(
            item
        ):
            raise SurchargeError(SurchargeProblem.MALFORMED)
        effective_date = _to_date(item["effective_date"])
        if effective_date in scheduled_values:
            raise SurchargeError(
                SurchargeProblem.DUPLICATE_EFFECTIVE_DATE,
                effective_date=effective_date,
            )
        try:
            value = _checked_value(kind, item["value"])
        except SurchargeError as error:
            raise SurchargeError(error.problem, effective_date=effective_date) from None
        scheduled_values[effective_date] = ScheduledValue(effective_date, value)
    return tuple(scheduled_values[day] for day in sorted(scheduled_values))


def _to_date(value: object) -> date:
    """Parse a stored effective date written as YYYY-MM-DD."""
    try:
        if isinstance(value, str) and len(value) == len("YYYY-MM-DD"):
            return date.fromisoformat(value)
    except ValueError:
        pass
    raise SurchargeError(SurchargeProblem.INVALID_EFFECTIVE_DATE)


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
