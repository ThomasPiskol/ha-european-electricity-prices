"""Asynchronous SMARD day-ahead price retrieval."""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from http import HTTPStatus

import aiohttp

from .price_models import (
    DE_LU,
    BiddingZone,
    PriceInterval,
    PriceSchedule,
    ScheduleStatus,
)
from .price_source import (
    DataSource,
    PriceAmbiguousDataError,
    PriceCommunicationError,
    PriceInvalidDataError,
    PriceRateLimitError,
    PriceRequestError,
    PriceServerError,
)

BASE_URL = "https://www.smard.de/app/chart_data/4169/DE-LU"
ATTRIBUTION = "Data: Bundesnetzagentur | SMARD.de, CC BY 4.0"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
INTERVAL = timedelta(minutes=15)
INTERVAL_MS = 15 * 60 * 1000
# SMARD documents no limit, so a rate-limit answer backs off for at least a minute.
MIN_BACKOFF_SECONDS = 60


def _retry_after(value: str | None) -> int:
    if value is None:
        return MIN_BACKOFF_SECONDS
    try:
        seconds = float(value)
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.utcoffset() is None:
                return MIN_BACKOFF_SECONDS
            seconds = (retry_at - datetime.now(UTC)).total_seconds()
        except ValueError, TypeError, OverflowError:
            return MIN_BACKOFF_SECONDS
    if not math.isfinite(seconds) or seconds < 0:
        return MIN_BACKOFF_SECONDS
    return max(MIN_BACKOFF_SECONDS, math.ceil(seconds))


def _ms(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _reject_constant(_name: str) -> None:
    msg = "SMARD returned a non-finite number"
    raise PriceInvalidDataError(msg)


def _decode(body: bytes) -> object:
    try:
        return json.loads(body, parse_float=Decimal, parse_constant=_reject_constant)
    except ValueError, RecursionError, ArithmeticError:
        msg = "SMARD returned malformed JSON"
        raise PriceInvalidDataError(msg) from None


def _timestamps(index: object) -> list[int]:
    timestamps = index.get("timestamps") if isinstance(index, dict) else None
    if not isinstance(timestamps, list) or not all(map(_is_int, timestamps)):
        msg = "SMARD returned an unexpected index"
        raise PriceInvalidDataError(msg)
    return sorted(timestamps)


def _week_end_ms(week: int) -> int:
    """Return the start of the next Monday in Berlin; a week can last 167 to 169 h."""
    monday = datetime.fromtimestamp(week / 1000, DE_LU.timezone)
    return _ms(monday + timedelta(days=7))


def _weekly_file(timestamps: list[int], moment: int) -> int | None:
    """
    Return the weekly file that holds a moment, as the index lists it.

    A moment after the newest week has no file yet, because SMARD adds a week
    when it starts publishing for it; a moment before the oldest never will.
    """
    starts = [timestamp for timestamp in timestamps if timestamp <= moment]
    if not starts:
        msg = "SMARD's index has no weekly file for the delivery day"
        raise PriceInvalidDataError(msg)
    if moment >= _week_end_ms(starts[-1]):
        return None
    return starts[-1]


def _price(value: object) -> Decimal | None:
    """Convert EUR/MWh to EUR/kWh exactly; null is a gap."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, Decimal | int):
        msg = "SMARD returned an invalid price"
        raise PriceInvalidDataError(msg)
    sign, digits, exponent = Decimal(value).as_tuple()
    if not isinstance(exponent, int):
        msg = "SMARD returned an invalid price"
        raise PriceInvalidDataError(msg)
    try:
        return Decimal((sign, digits, exponent - 3))
    except InvalidOperation:
        msg = "SMARD returned a price that cannot be represented"
        raise PriceInvalidDataError(msg) from None


def _series(weekly: object) -> list[tuple[int, Decimal | None]]:
    rows = weekly.get("series") if isinstance(weekly, dict) else None
    if not isinstance(rows, list):
        msg = "SMARD returned an unexpected weekly file"
        raise PriceInvalidDataError(msg)
    series: list[tuple[int, Decimal | None]] = []
    for row in rows:
        if (
            not isinstance(row, list)
            or len(row) != 2  # noqa: PLR2004 -- [timestamp, price] pairs.
            or not _is_int(row[0])
            or row[0] % INTERVAL_MS
        ):
            msg = "SMARD returned an unexpected weekly file"
            raise PriceInvalidDataError(msg)
        series.append((row[0], _price(row[1])))
    return series


class SmardPriceClient:
    """Retrieve SMARD price schedules using a caller-owned HTTP session."""

    data_source = DataSource.SMARD
    attribution = ATTRIBUTION

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Reuse the supplied session; SMARD needs no credentials."""
        self._session = session

    async def _async_get_json(self, url: str) -> object:
        try:
            async with self._session.get(
                url,
                timeout=aiohttp.ClientTimeout(total=30),
                allow_redirects=False,
            ) as response:
                if response.status == HTTPStatus.TOO_MANY_REQUESTS:
                    raise PriceRateLimitError(
                        _retry_after(response.headers.get("Retry-After"))
                    )
                if response.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
                    msg = "SMARD returned a server error"
                    raise PriceServerError(msg)
                if response.status != HTTPStatus.OK:
                    msg = "SMARD rejected the price request"
                    raise PriceRequestError(msg)
                body = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                        msg = "SMARD response exceeds the 5 MiB limit"
                        raise PriceInvalidDataError(msg)
                    body.extend(chunk)
        except TimeoutError:
            msg = "Timed out retrieving SMARD prices"
            raise PriceCommunicationError(msg) from None
        except aiohttp.ClientError:
            msg = "Unable to retrieve SMARD prices"
            raise PriceCommunicationError(msg) from None
        return _decode(bytes(body))

    async def async_fetch_day(self, zone: BiddingZone, day: date) -> PriceSchedule:
        """
        Fetch one delivery day of the supported zone.

        Null and absent values are gaps: a day with some is partial, and a day
        with nothing but gaps has no data.
        """
        if zone != DE_LU:
            msg = "Unsupported zone"
            raise ValueError(msg)
        start = datetime.combine(day, time.min, zone.timezone).astimezone(UTC)
        end = datetime.combine(
            day + timedelta(days=1), time.min, zone.timezone
        ).astimezone(UTC)
        timestamps = _timestamps(
            await self._async_get_json(f"{BASE_URL}/index_quarterhour.json")
        )
        weeks = sorted(
            {
                week
                for moment in (_ms(start), _ms(end) - INTERVAL_MS)
                if (week := _weekly_file(timestamps, moment)) is not None
            }
        )
        rows: list[tuple[int, Decimal | None]] = []
        for week in weeks:
            weekly = await self._async_get_json(
                f"{BASE_URL}/4169_DE-LU_quarterhour_{week}.json"
            )
            rows.extend(_series(weekly))
        known: dict[int, Decimal] = {}
        seen: set[int] = set()
        for moment, price in rows:
            if moment in seen:
                msg = "SMARD returned conflicting prices for one quarter hour"
                raise PriceAmbiguousDataError(msg)
            seen.add(moment)
            if price is not None and _ms(start) <= moment < _ms(end):
                known[moment] = price
        intervals = tuple(
            PriceInterval(
                begin := datetime.fromtimestamp(moment / 1000, UTC),
                begin + INTERVAL,
                known[moment],
            )
            for moment in sorted(known)
        )
        if not intervals:
            status = ScheduleStatus.NO_DATA
        elif len(intervals) < (end - start) // INTERVAL:
            status = ScheduleStatus.PARTIAL
        else:
            status = ScheduleStatus.COMPLETE
        return PriceSchedule(
            zone,
            day,
            start,
            end,
            zone.currency if intervals else None,
            status,
            intervals,
        )
