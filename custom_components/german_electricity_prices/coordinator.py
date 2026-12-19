"""German Electricity Prices coordinator."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOGGER
from .price_cache import InvalidCacheError
from .price_models import DE_LU, PriceSchedule, ScheduleStatus
from .price_source import DataSource, PriceRateLimitError, PriceSourceError
from .refresh import (
    UNUSABLE_RETRY_INTERVAL,
    ErrorCategory,
    RefreshStatus,
    RetryState,
    backoff_delay,
    classify,
    days_to_request,
    is_transient,
    next_refresh,
    worst_failure,
)

if TYPE_CHECKING:
    from datetime import date

    from homeassistant.core import CALLBACK_TYPE, HomeAssistant

    from .data import ElectricityPricesConfigEntry
    from .price_cache import PriceCache
    from .price_source import PriceSource


# https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
class ElectricityPricesDataUpdateCoordinator(
    DataUpdateCoordinator[tuple[PriceSchedule, ...]],
):
    """Fetch and share one data source's DE-LU price schedules, offline-first."""

    config_entry: ElectricityPricesConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ElectricityPricesConfigEntry,
        source: PriceSource,
        cache: PriceCache,
        retry: RetryState,
    ) -> None:
        """Initialize without a fixed polling interval; refreshes are scheduled here."""
        super().__init__(
            hass,
            LOGGER,
            name=f"{DOMAIN} {source.data_source.value}",
            config_entry=config_entry,
        )
        self._source = source
        self._cache = cache
        self._retry = retry
        self._schedules: dict[date, PriceSchedule] = {}
        self._lock = asyncio.Lock()
        self._unsub_timer: CALLBACK_TYPE | None = None
        self._awaiting_first_refresh = True
        self._pending_verification: set[date] = set()
        self._auth_failed = False
        self._deferred_retry: datetime | None = None
        self._storage_failed = False
        self._failure: ErrorCategory | None = None
        self.refresh_status = RefreshStatus.PENDING
        self.last_successful_refresh: datetime | None = None
        self.data = ()

    @property
    def data_source(self) -> DataSource:
        """Return the data source this coordinator serves."""
        return self._source.data_source

    @property
    def attribution(self) -> str:
        """Return the credit its data source requires."""
        return self._source.attribution

    @property
    def error_category(self) -> ErrorCategory | None:
        """Return the current failure; retrieval failures outrank storage ones."""
        if self.refresh_status is RefreshStatus.ERROR:
            return self._failure
        return ErrorCategory.STORAGE if self._storage_failed else None

    async def async_restore(self) -> None:
        """Restore validated cached coverage; this is not a successful refresh."""
        try:
            cached = await self._cache.async_load(dt_util.utcnow())
        except InvalidCacheError:
            self.logger.warning("Ignoring invalid cached prices; refetching")
            self._storage_failed = True
            return
        if cached is None:
            return
        self._schedules = {item.delivery_date: item for item in cached.schedules}
        self._pending_verification = set(self._schedules)
        self.last_successful_refresh = cached.last_successful_refresh
        self.data = self._known_schedules()

    def verified_schedules(self) -> tuple[PriceSchedule, ...]:
        """Return the schedules this process has verified with the data source."""
        return tuple(
            schedule
            for day, schedule in self._schedules.items()
            if day not in self._pending_verification
        )

    def resume(self, verified: tuple[PriceSchedule, ...]) -> None:
        """
        Trust restored schedules that an earlier load already verified.

        A reload for an options change then recomputes prices from the cache
        without asking the data source again.
        """
        resumed = {
            schedule.delivery_date
            for schedule in verified
            if self._schedules.get(schedule.delivery_date) == schedule
        }
        if resumed:
            self._pending_verification -= resumed
            self.refresh_status = RefreshStatus.OK

    async def async_adopt(self, schedules: tuple[PriceSchedule, ...]) -> None:
        """Adopt complete schedules verified moments ago, e.g. by the config flow."""
        now = dt_util.utcnow()
        today = now.astimezone(DE_LU.timezone).date()
        adopted = {
            schedule.delivery_date: schedule
            for schedule in schedules
            if schedule.status is ScheduleStatus.COMPLETE
            and schedule.delivery_date in (today, today + timedelta(days=1))
        }
        if not adopted:
            return
        self._schedules |= adopted
        self._pending_verification.difference_update(adopted)
        self.data = self._known_schedules()
        await self._async_record_success(now)

    def retry_after_failed_setup(self) -> None:
        """
        Keep refreshing on schedule although the first refresh failed.

        Setup normally abandons a coordinator whose first refresh fails, and
        with it the retry. When the entry loads on other data sources, this
        coordinator must still retry on its own.
        """
        if self._deferred_retry is not None:
            self._schedule_refresh_at(self._deferred_retry)
            self._deferred_retry = None

    async def async_shutdown(self) -> None:
        """Cancel the scheduled refresh and ignore new runs."""
        self._cancel_timer()
        await super().async_shutdown()

    def _known_schedules(self) -> tuple[PriceSchedule, ...]:
        return tuple(sorted(self._schedules.values(), key=lambda s: s.delivery_date))

    def _has_coverage(self, now: datetime) -> bool:
        return any(
            interval.end > now
            for schedule in self._schedules.values()
            for interval in schedule.intervals
        )

    def _cancel_timer(self) -> None:
        if self._unsub_timer is not None:
            self._unsub_timer()
            self._unsub_timer = None

    def _schedule_refresh_at(self, when: datetime) -> None:
        self._cancel_timer()
        if not self._shutdown_requested:
            self._unsub_timer = async_track_point_in_utc_time(
                self.hass, self._async_timer_fired, when
            )

    async def _async_timer_fired(self, _now: datetime) -> None:
        self._unsub_timer = None
        await self.async_refresh()

    async def _async_update_data(self) -> tuple[PriceSchedule, ...]:
        """Fetch each delivery day separately and keep every validated result."""
        if self._lock.locked() or self._auth_failed:
            return self._known_schedules()
        async with self._lock, self._retry.lock:
            return await self._async_refresh_days()

    async def _async_refresh_days(self) -> tuple[PriceSchedule, ...]:
        now = dt_util.utcnow()
        first = self._awaiting_first_refresh
        if self._retry.not_before is not None and now < self._retry.not_before:
            if first and not self._has_coverage(now):
                msg = "A previous failure is still backing off"
                raise UpdateFailed(msg)
            # Setup succeeds on restored coverage, so later failures must reschedule.
            self._awaiting_first_refresh = False
            self._schedule_refresh_at(self._retry.not_before)
            return self._known_schedules()

        today = now.astimezone(DE_LU.timezone).date()
        days = (today, today + timedelta(days=1))
        requested = days_to_request(
            self._schedules,
            now,
            pending_verification=self._pending_verification,
        )
        fetched: dict[date, PriceSchedule] = {}
        failures: list[PriceSourceError] = []
        for day in requested:
            try:
                fetched[day] = await self._source.async_fetch_day(DE_LU, day)
            except PriceSourceError as error:
                failures.append(error)
                if classify(error) in (
                    ErrorCategory.AUTHENTICATION,
                    ErrorCategory.RATE_LIMIT,
                ):
                    break
        now = dt_util.utcnow()
        self._awaiting_first_refresh = False
        self._pending_verification.difference_update(fetched)
        self._schedules = {
            day: schedule
            for day, schedule in (self._schedules | fetched).items()
            if day in days
        }
        if not requested:
            # Nothing was retrieved, so refresh health stays as it was.
            self._schedule_refresh_at(next_refresh(self._schedules, now))
            return self._known_schedules()
        if not failures:
            await self._async_record_success(now)
            return self._known_schedules()

        failure = worst_failure(failures)
        category = classify(failure)
        if fetched:
            await self._async_persist(now)
        self.refresh_status = RefreshStatus.ERROR
        self._failure = category
        self.logger.warning("Price refresh failed (%s)", category.value)

        # Setup without any usable coverage fails instead of inventing prices.
        abort_setup = first and not self._has_coverage(now)
        # Only ENTSO-E has credentials the operator can replace.
        if (
            category is ErrorCategory.AUTHENTICATION
            and self.data_source is DataSource.ENTSOE
        ):
            self._auth_failed = True
            if abort_setup:
                raise ConfigEntryAuthFailed(failure) from failure
            self.config_entry.async_start_reauth(self.hass)
        else:
            self._plan_retry(now, failure, category, schedule=not abort_setup)
            if abort_setup:
                raise UpdateFailed(failure) from failure
        return self._known_schedules()

    def _plan_retry(
        self,
        now: datetime,
        failure: PriceSourceError,
        category: ErrorCategory,
        *,
        schedule: bool,
    ) -> None:
        if isinstance(failure, PriceRateLimitError):
            when = self._retry.defer_rate_limit(now, failure)
        elif is_transient(category):
            self._retry.failures += 1
            when = now + backoff_delay(self._retry.failures)
            self._retry.not_before = when
            self._retry.rate_limited = False
        else:
            when = now + UNUSABLE_RETRY_INTERVAL
            self._retry.not_before = None
            self._retry.rate_limited = False
        if schedule:
            self._schedule_refresh_at(when)
        else:
            self._deferred_retry = when

    async def _async_record_success(self, now: datetime) -> None:
        self.refresh_status = RefreshStatus.OK
        self._failure = None
        self._retry.failures = 0
        self._retry.not_before = None
        self._retry.rate_limited = False
        self.last_successful_refresh = now
        await self._async_persist(now)
        self._schedule_refresh_at(next_refresh(self._schedules, now))

    async def _async_persist(self, now: datetime) -> None:
        saved = await self._cache.async_save(
            self._known_schedules(), self.last_successful_refresh, now
        )
        if not saved:
            self.logger.warning("Unable to persist the price cache")
        self._storage_failed = not saved
