"""Typed market-day price data, independent of Home Assistant entities."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

if TYPE_CHECKING:
    from datetime import date, datetime
    from decimal import Decimal


@dataclass(frozen=True, slots=True)
class BiddingZone:
    """A supported market identity, delivery-day time zone and price currency."""

    code: str
    eic: str
    timezone: ZoneInfo
    currency: str


DE_LU = BiddingZone("DE_LU", "10Y1001A1001A82H", ZoneInfo("Europe/Berlin"), "EUR")


class ScheduleStatus(StrEnum):
    """Coverage of a delivery day."""

    COMPLETE = "complete"
    PARTIAL = "partial"
    NO_DATA = "no_data"


@dataclass(frozen=True, slots=True)
class PriceInterval:
    """A price in source currency/kWh over a half-open UTC interval."""

    start: datetime
    end: datetime
    price: Decimal


@dataclass(frozen=True, slots=True)
class PriceSchedule:
    """A delivery day's verified intervals and publication outcome."""

    zone: BiddingZone
    delivery_date: date
    start: datetime
    end: datetime
    currency: str | None
    status: ScheduleStatus
    intervals: tuple[PriceInterval, ...]
