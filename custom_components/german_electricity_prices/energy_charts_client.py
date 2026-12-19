"""Asynchronous Energy-Charts day-ahead price retrieval."""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from http import HTTPStatus
from itertools import pairwise
from typing import TYPE_CHECKING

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
    PriceCommunicationError,
    PriceInvalidDataError,
    PriceRateLimitError,
    PriceRequestError,
    PriceServerError,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

API_URL = "https://api.energy-charts.info/price"
ATTRIBUTION = (
    "Data: Energy-Charts.info (Fraunhofer ISE), Bundesnetzagentur | SMARD.de, CC BY 4.0"
)
PRICE_UNIT = "EUR / MWh"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
# The documented limit is 2 requests per minute, so one minute is the shortest backoff.
MIN_BACKOFF_SECONDS = 60
# The API states no resolution, so it is inferred from the spacing of the starts.
RESOLUTIONS = (900, 3600)
# Energy-Charts answers 404 "no content available" for a day it has not published.
NO_CONTENT = "no content available"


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


def _reject_constant(_name: str) -> None:
    msg = "Price amounts must be finite"
    raise PriceInvalidDataError(msg)


def _per_kwh(value: object) -> Decimal | None:
    """Convert a EUR/MWh amount exactly to EUR/kWh; null stays a gap."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        msg = "Invalid price amount"
        raise PriceInvalidDataError(msg)
    sign, digits, exponent = Decimal(value).as_tuple()
    if not isinstance(exponent, int):
        msg = "Price amounts must be finite"
        raise PriceInvalidDataError(msg)
    # Shift the unit exactly, without rounding to the decimal context precision.
    try:
        return Decimal((sign, digits, exponent - 3))
    except InvalidOperation:
        msg = "Price amount cannot be represented in kWh"
        raise PriceInvalidDataError(msg) from None


def _no_data(zone: BiddingZone, start: datetime, end: datetime) -> PriceSchedule:
    return PriceSchedule(
        zone,
        start.astimezone(zone.timezone).date(),
        start,
        end,
        None,
        ScheduleStatus.NO_DATA,
        (),
    )


def _series(document: object) -> tuple[list[int], list[object]]:
    if not isinstance(document, dict) or document.get("unit") != PRICE_UNIT:
        msg = "Unsupported price document or unit"
        raise PriceInvalidDataError(msg)
    starts = document.get("unix_seconds")
    prices = document.get("price")
    if (
        not isinstance(starts, list)
        or not isinstance(prices, list)
        or len(starts) != len(prices)
        or any(isinstance(s, bool) or not isinstance(s, int) for s in starts)
        or any(left >= right for left, right in pairwise(starts))
    ):
        msg = "Invalid price series"
        raise PriceInvalidDataError(msg)
    return starts, prices


def _decode_schedule(
    body: bytes, zone: BiddingZone, start: datetime, end: datetime
) -> PriceSchedule:
    try:
        document = json.loads(
            body, parse_float=Decimal, parse_constant=_reject_constant
        )
    except ValueError, RecursionError:
        msg = "Malformed price JSON"
        raise PriceInvalidDataError(msg) from None
    starts, prices = _series(document)
    window = [
        (second, price)
        for second, price in zip(starts, prices, strict=True)
        if start.timestamp() <= second < end.timestamp()
    ]
    if not window:
        return _no_data(zone, start, end)
    gaps = [right - left for (left, _), (right, _) in pairwise(window)]
    resolution = min(gaps, default=None)
    if resolution not in RESOLUTIONS or any(gap % resolution for gap in gaps):
        msg = "Unsupported price resolution"
        raise PriceInvalidDataError(msg)
    step = timedelta(seconds=resolution)
    intervals: list[PriceInterval] = []
    for second, price in window:
        amount = _per_kwh(price)
        interval_start = datetime.fromtimestamp(second, UTC)
        if interval_start + step > end:
            msg = "Price interval exceeds the delivery day"
            raise PriceInvalidDataError(msg)
        if amount is not None:
            intervals.append(
                PriceInterval(interval_start, interval_start + step, amount)
            )
    if not intervals:
        return _no_data(zone, start, end)
    complete = (
        intervals[0].start == start
        and intervals[-1].end == end
        and all(left.end == right.start for left, right in pairwise(intervals))
    )
    return PriceSchedule(
        zone,
        start.astimezone(zone.timezone).date(),
        start,
        end,
        zone.currency,
        ScheduleStatus.COMPLETE if complete else ScheduleStatus.PARTIAL,
        tuple(intervals),
    )


class EnergyChartsPriceClient:
    """Retrieve Energy-Charts price schedules using a caller-owned HTTP session."""

    data_source = DataSource.ENERGY_CHARTS
    attribution = ATTRIBUTION

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Reuse the supplied session."""
        self._session = session

    async def _async_request(self, params: Mapping[str, str]) -> tuple[bytes, int]:
        try:
            async with self._session.get(
                API_URL,
                params=params,
                timeout=aiohttp.ClientTimeout(total=30),
                allow_redirects=False,
                auto_decompress=True,
            ) as response:
                if response.status == HTTPStatus.TOO_MANY_REQUESTS:
                    raise PriceRateLimitError(
                        _retry_after(response.headers.get("Retry-After"))
                    )
                if response.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
                    msg = "Energy-Charts returned a server error"
                    raise PriceServerError(msg)
                if response.status not in (HTTPStatus.OK, HTTPStatus.NOT_FOUND):
                    msg = "Energy-Charts rejected the price request"
                    raise PriceRequestError(msg)
                body = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                        msg = "Price response exceeds the 5 MiB limit"
                        raise PriceInvalidDataError(msg)
                    body.extend(chunk)
                return bytes(body), response.status
        except TimeoutError:
            msg = "Timed out retrieving Energy-Charts prices"
            raise PriceCommunicationError(msg) from None
        except aiohttp.ClientError:
            msg = "Unable to retrieve Energy-Charts prices"
            raise PriceCommunicationError(msg) from None

    async def async_fetch_day(self, zone: BiddingZone, day: date) -> PriceSchedule:
        """Fetch one delivery day of the supported zone with a single request."""
        if zone != DE_LU:
            msg = "Unsupported zone"
            raise ValueError(msg)
        start = datetime.combine(day, time.min, zone.timezone).astimezone(UTC)
        end = datetime.combine(
            day + timedelta(days=1), time.min, zone.timezone
        ).astimezone(UTC)
        body, status = await self._async_request(
            {"bzn": "DE-LU", "start": day.isoformat(), "end": day.isoformat()}
        )
        if status == HTTPStatus.NOT_FOUND:
            text = body.decode("utf-8", "replace").strip().casefold()
            if text.startswith(NO_CONTENT):
                return _no_data(zone, start, end)
            msg = "Energy-Charts rejected the price request"
            raise PriceRequestError(msg)
        return _decode_schedule(body, zone, start, end)
