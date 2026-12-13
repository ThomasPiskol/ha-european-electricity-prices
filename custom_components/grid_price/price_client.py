"""Asynchronous ENTSO-E day-ahead price retrieval."""

from __future__ import annotations

import asyncio
import math
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from http import HTTPStatus
from itertools import pairwise
from typing import TYPE_CHECKING
from xml.etree import ElementTree as ET

import aiohttp

from .price_models import (
    DE_LU,
    Auction,
    BiddingZone,
    PriceInterval,
    PriceSchedule,
    ScheduleStatus,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

API_URL = "https://web-api.tp.entsoe.eu/api"
SEQUENCE_FIELD = "classificationSequence_AttributeInstanceComponent.position"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_DELIVERY_DAYS = 2
MAX_SERIES = 100
MIN_BACKOFF_SECONDS = 600
RESOLUTIONS = {
    "PT15M": timedelta(minutes=15),
    "PT30M": timedelta(minutes=30),
    "PT60M": timedelta(hours=1),
}


class EntsoePriceError(Exception):
    """A safe price retrieval failure, without raw upstream content."""


class EntsoeRequestError(EntsoePriceError):
    """ENTSO-E rejected the request for a reason other than no-data."""


class EntsoeInvalidDocumentError(EntsoePriceError):
    """The response cannot be interpreted as verified price data."""


class EntsoeAmbiguousDataError(EntsoeInvalidDocumentError):
    """Several series claim conflicting coverage."""


class EntsoeAuthenticationError(EntsoePriceError):
    """ENTSO-E explicitly rejected authentication."""


class EntsoeCommunicationError(EntsoePriceError):
    """A timeout or transport failure prevented retrieval."""


class EntsoeServerError(EntsoePriceError):
    """ENTSO-E returned an upstream server failure."""


class EntsoeRateLimitError(EntsoePriceError):
    """ENTSO-E requires a backoff before further requests."""

    def __init__(self, retry_after: int) -> None:
        """Carry sanitized retry guidance, in seconds."""
        super().__init__("ENTSO-E rate limited the price request")
        self.retry_after = retry_after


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


def _text(element: ET.Element, name: str) -> str:
    path = "/".join(f"{{*}}{part}" for part in name.split("/"))
    value = element.findtext(path)
    if value is None or not value.strip():
        msg = "Missing price document field"
        raise EntsoeInvalidDocumentError(msg)
    return value.strip()


def _timestamp(value: str) -> datetime:
    try:
        result = datetime.fromisoformat(value)
        if result.utcoffset() is None:
            msg = "Price period timestamps must be timezone-aware"
            raise EntsoeInvalidDocumentError(msg)
        return result.astimezone(UTC)
    except ValueError, OverflowError:
        msg = "Invalid price period timestamp"
        raise EntsoeInvalidDocumentError(msg) from None


def _price(value: str) -> Decimal:
    try:
        amount = Decimal(value)
    except InvalidOperation:
        msg = "Invalid price amount"
        raise EntsoeInvalidDocumentError(msg) from None
    sign, digits, exponent = amount.as_tuple()
    if not isinstance(exponent, int):
        msg = "Price amounts must be finite"
        raise EntsoeInvalidDocumentError(msg)
    # Shift the unit exactly, without rounding to the decimal context precision.
    try:
        converted = Decimal((sign, digits, exponent - 3))
    except InvalidOperation:
        msg = "Price amount cannot be represented in kWh"
        raise EntsoeInvalidDocumentError(msg) from None
    if not converted.is_finite():
        msg = "Converted price amounts must be finite"
        raise EntsoeInvalidDocumentError(msg)
    return converted


def _period_intervals(
    period: ET.Element, curve: str, start: datetime, end: datetime
) -> list[PriceInterval]:
    period_start = _timestamp(_text(period, "timeInterval/start"))
    period_end = _timestamp(_text(period, "timeInterval/end"))
    resolution = RESOLUTIONS.get(_text(period, "resolution"))
    if (
        resolution is None
        or period_end <= period_start
        or period_start < start
        or period_end > end
        or (period_end - period_start) % resolution
    ):
        msg = "Invalid price period or unsupported resolution"
        raise EntsoeInvalidDocumentError(msg)
    count = (period_end - period_start) // resolution
    try:
        points = sorted(
            (
                int(_text(point, "position")),
                _price(_text(point, "price.amount")),
            )
            for point in period.findall("{*}Point")
        )
    except ValueError:
        msg = "Invalid price point position"
        raise EntsoeInvalidDocumentError(msg) from None
    positions = [position for position, _ in points]
    if (
        len(set(positions)) != len(positions)
        or any(position < 1 or position > count for position in positions)
        or (curve == "A03" and (not positions or positions[0] != 1))
    ):
        msg = "Invalid or duplicate price point positions"
        raise EntsoeInvalidDocumentError(msg)
    intervals: list[PriceInterval] = []
    for index, (position, price) in enumerate(points):
        stop = position + 1
        if curve == "A03":
            stop = points[index + 1][0] if index + 1 < len(points) else count + 1
        for slot in range(position, stop):
            interval_start = period_start + (slot - 1) * resolution
            intervals.append(
                PriceInterval(interval_start, interval_start + resolution, price)
            )
    return intervals


def _series_intervals(
    series: ET.Element,
    zone: BiddingZone,
    auction: Auction,
    start: datetime,
    end: datetime,
) -> list[PriceInterval]:
    curve = _text(series, "curveType")
    if (
        _text(series, "in_Domain.mRID") != zone.eic
        or _text(series, "out_Domain.mRID") != zone.eic
        or _text(series, "contract_MarketAgreement.type") != "A01"
        or _text(series, SEQUENCE_FIELD) != auction.sequence
        or _text(series, "price_Measure_Unit.name") != "MWH"
        or _text(series, "currency_Unit.name") != zone.currency
        or curve not in ("A01", "A03")
    ):
        msg = "Unsupported or inconsistent price series metadata"
        raise EntsoeInvalidDocumentError(msg)
    periods = series.findall("{*}Period")
    if not periods:
        msg = "Price series has no periods"
        raise EntsoeInvalidDocumentError(msg)
    return [
        interval
        for period in periods
        for interval in _period_intervals(period, curve, start, end)
    ]


def _decode_schedule(  # noqa: PLR0913, PLR0917 -- Decoding needs the full request identity.
    body: bytes,
    status: int,
    zone: BiddingZone,
    auction: Auction,
    start: datetime,
    end: datetime,
) -> PriceSchedule:
    try:
        text = body.decode("utf-8-sig")
        if "<!DOCTYPE" in text or "<!ENTITY" in text:
            msg = "Price XML declarations are unsupported"
            raise EntsoeInvalidDocumentError(msg)
        document = ET.fromstring(text)  # noqa: S314 -- DTD/entities rejected above.
    except ET.ParseError, UnicodeDecodeError:
        msg = "Malformed price XML"
        raise EntsoeInvalidDocumentError(msg) from None

    if document.tag.split("}")[-1] == "Acknowledgement_MarketDocument":
        reasons = document.findall("{*}Reason")
        if not reasons or not all(
            _text(reason, "code") == "999"
            and _text(reason, "text").casefold().startswith("no matching data found")
            for reason in reasons
        ):
            msg = "ENTSO-E rejected the price request"
            raise EntsoeRequestError(msg)
        return PriceSchedule(
            zone,
            start.astimezone(zone.timezone).date(),
            start,
            end,
            None,
            ScheduleStatus.NO_DATA,
            (),
        )

    if status != HTTPStatus.OK:
        msg = "ENTSO-E rejected the price request"
        raise EntsoeRequestError(msg)
    if (
        document.tag.split("}")[-1] != "Publication_MarketDocument"
        or _text(document, "type") != "A44"
    ):
        msg = "Unsupported price document"
        raise EntsoeInvalidDocumentError(msg)
    series_list = document.findall("{*}TimeSeries")
    if not series_list or len(series_list) >= MAX_SERIES:
        msg = "Missing or potentially truncated price series"
        raise EntsoeInvalidDocumentError(msg)
    all_intervals: list[PriceInterval] = []
    for series in series_list:
        all_intervals.extend(_series_intervals(series, zone, auction, start, end))
    intervals = sorted(set(all_intervals), key=lambda interval: interval.start)
    if any(left.end > right.start for left, right in pairwise(intervals)):
        msg = "Conflicting price series coverage"
        raise EntsoeAmbiguousDataError(msg)
    complete = (
        bool(intervals)
        and intervals[0].start == start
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


class EntsoePriceClient:
    """Retrieve price schedules using a caller-owned HTTP session."""

    def __init__(
        self,
        token: str,
        session: aiohttp.ClientSession,
        auction: Auction = Auction.SDAC,
    ) -> None:
        """Keep credentials private and reuse the supplied session."""
        self._token = token
        self._session = session
        self.auction = auction

    async def _async_request(self, params: dict[str, str]) -> tuple[bytes, int]:
        try:
            async with self._session.get(
                API_URL,
                params=params,
                timeout=aiohttp.ClientTimeout(total=30),
                allow_redirects=False,
                auto_decompress=True,
            ) as response:
                if response.status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN):
                    msg = "ENTSO-E rejected authentication"
                    raise EntsoeAuthenticationError(msg)
                if response.status == HTTPStatus.TOO_MANY_REQUESTS:
                    raise EntsoeRateLimitError(
                        _retry_after(response.headers.get("Retry-After"))
                    )
                if response.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
                    msg = "ENTSO-E returned a server error"
                    raise EntsoeServerError(msg)
                if response.status not in (HTTPStatus.OK, HTTPStatus.BAD_REQUEST):
                    msg = "ENTSO-E rejected the price request"
                    raise EntsoeRequestError(msg)
                body = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                        msg = "Price response exceeds the 5 MiB limit"
                        raise EntsoeInvalidDocumentError(msg)
                    body.extend(chunk)
                return bytes(body), response.status
        except TimeoutError:
            msg = "Timed out retrieving ENTSO-E prices"
            raise EntsoeCommunicationError(msg) from None
        except aiohttp.ClientError:
            msg = "Unable to retrieve ENTSO-E prices"
            raise EntsoeCommunicationError(msg) from None

    async def async_fetch(
        self, zone: BiddingZone, start: datetime, end: datetime
    ) -> tuple[PriceSchedule, ...]:
        """Fetch one or two complete delivery-day windows of the supported zone."""
        if zone != DE_LU or start.utcoffset() is None or end.utcoffset() is None:
            msg = "Invalid zone or timezone-naive delivery window"
            raise ValueError(msg)
        local_start = start.astimezone(zone.timezone)
        local_end = end.astimezone(zone.timezone)
        if (
            local_start.time() != time.min
            or local_end.time() != time.min
            or not 1
            <= (local_end.date() - local_start.date()).days
            <= MAX_DELIVERY_DAYS
        ):
            msg = "Expected one or two midnight-to-midnight delivery days"
            raise ValueError(msg)
        schedules: list[PriceSchedule] = []
        day = local_start.date()
        while day < local_end.date():
            next_day = day + timedelta(days=1)
            schedules.append(
                await self._async_fetch_day(
                    zone,
                    datetime.combine(day, time.min, zone.timezone).astimezone(UTC),
                    datetime.combine(next_day, time.min, zone.timezone).astimezone(UTC),
                )
            )
            day = next_day
        return tuple(schedules)

    async def async_fetch_day(self, zone: BiddingZone, day: date) -> PriceSchedule:
        """Fetch one complete delivery day of the supported zone."""
        if zone != DE_LU:
            msg = "Unsupported zone"
            raise ValueError(msg)
        return await self._async_fetch_day(
            zone,
            datetime.combine(day, time.min, zone.timezone).astimezone(UTC),
            datetime.combine(
                day + timedelta(days=1), time.min, zone.timezone
            ).astimezone(UTC),
        )

    async def async_fetch_days(
        self, zone: BiddingZone, days: Sequence[date]
    ) -> dict[date, PriceSchedule | EntsoePriceError]:
        """
        Fetch delivery days concurrently; each keeps its own outcome.

        ENTSO-E answers in many seconds, so sequential requests multiply the wait.
        """
        results = await asyncio.gather(
            *(self.async_fetch_day(zone, day) for day in days),
            return_exceptions=True,
        )
        outcomes: dict[date, PriceSchedule | EntsoePriceError] = {}
        for day, result in zip(days, results, strict=True):
            if isinstance(result, BaseException) and not isinstance(
                result, EntsoePriceError
            ):
                raise result
            outcomes[day] = result
        return outcomes

    async def _async_fetch_day(
        self, zone: BiddingZone, start: datetime, end: datetime
    ) -> PriceSchedule:
        params = {
            "securityToken": self._token,
            "documentType": "A44",
            "in_Domain": zone.eic,
            "out_Domain": zone.eic,
            "contract_MarketAgreement.type": "A01",
            "periodStart": start.strftime("%Y%m%d%H%M"),
            "periodEnd": end.strftime("%Y%m%d%H%M"),
            SEQUENCE_FIELD: self.auction.sequence,
        }
        body, status = await self._async_request(params)
        return await asyncio.to_thread(
            _decode_schedule, body, status, zone, self.auction, start, end
        )
