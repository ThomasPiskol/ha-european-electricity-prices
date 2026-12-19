"""Runtime types for German Electricity Prices."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from .combine import combine_schedules
from .const import CONF_SOURCE_PRIORITY, CONF_SURCHARGES, DOMAIN
from .price_source import DataSource
from .refresh import RetryState
from .tariff import surcharges_from_options

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.loader import Integration

    from .coordinator import ElectricityPricesDataUpdateCoordinator
    from .price_models import PriceSchedule
    from .tariff import Surcharge


type ElectricityPricesConfigEntry = ConfigEntry[ElectricityPricesData]


@dataclass
class ElectricityPricesData:
    """Shared German Electricity Prices runtime data."""

    coordinators: tuple[ElectricityPricesDataUpdateCoordinator, ...]
    integration: Integration
    surcharges: tuple[Surcharge, ...]
    _combined: (
        tuple[
            tuple[tuple[PriceSchedule, ...], ...],
            tuple[PriceSchedule, ...],
        ]
        | None
    ) = field(default=None, init=False, repr=False)

    @property
    def coordinator(self) -> ElectricityPricesDataUpdateCoordinator:
        """Return the highest-priority data source's coordinator, used by actions."""
        return self.coordinators[0]

    @property
    def combined_schedules(self) -> tuple[PriceSchedule, ...]:
        """
        Return the combined price schedule of the sources' known prices.

        The combination follows the source priority and ignores refresh health.
        It is recomputed only when a source's schedules changed.
        """
        known = tuple(coordinator.data or () for coordinator in self.coordinators)
        if self._combined is None or self._combined[0] != known:
            combined = combine_schedules(
                {
                    coordinator.data_source: schedules
                    for coordinator, schedules in zip(
                        self.coordinators, known, strict=True
                    )
                }
            )
            self._combined = (known, combined)
        return self._combined[1]


def entry_surcharges(entry: ConfigEntry) -> tuple[Surcharge, ...]:
    """Return the entry's validated surcharges in configured order, if any."""
    return surcharges_from_options(entry.options.get(CONF_SURCHARGES))


def entry_source_priority(entry: ConfigEntry) -> tuple[DataSource, ...]:
    """
    Return the entry's data sources, most preferred first.

    An entry without a stored source priority predates the choice of data
    sources and uses ENTSO-E only. Unknown or repeated stored values are
    ignored, so the result is empty only if the stored list holds no data source.
    """
    stored = entry.data.get(CONF_SOURCE_PRIORITY)
    if stored is None:
        return (DataSource.ENTSOE,)
    known = {source.value: source for source in DataSource}
    return tuple(
        dict.fromkeys(known[value] for value in stored if value in known)
        if isinstance(stored, list)
        else ()
    )


def entry_retry_state(
    hass: HomeAssistant, entry: ConfigEntry, data_source: DataSource
) -> RetryState:
    """Share one source's request limits even when it has no loaded coordinator."""
    return (
        hass.data.setdefault(DOMAIN, {})
        .setdefault(entry.entry_id, {})
        .setdefault(data_source, RetryState())
    )


PREFETCH_KEY = "prefetched"
VERIFIED_KEY = "verified"
PREFETCH_MAX_AGE = timedelta(minutes=2)


def _store(
    hass: HomeAssistant,
    key: str,
    data_source: DataSource,
    schedules: tuple[PriceSchedule, ...],
) -> None:
    hass.data.setdefault(DOMAIN, {})[key, data_source] = (datetime.now(UTC), schedules)


def _pop(
    hass: HomeAssistant, key: str, data_source: DataSource
) -> tuple[PriceSchedule, ...]:
    """Return fresh schedules, once."""
    stored = hass.data.setdefault(DOMAIN, {}).pop((key, data_source), None)
    if stored is None:
        return ()
    stored_at, schedules = stored
    if datetime.now(UTC) - stored_at > PREFETCH_MAX_AGE:
        return ()
    return schedules


def store_prefetched(
    hass: HomeAssistant, data_source: DataSource, schedules: tuple[PriceSchedule, ...]
) -> None:
    """Keep schedules the config flow just verified so setup need not refetch."""
    _store(hass, PREFETCH_KEY, data_source, schedules)


def pop_prefetched(
    hass: HomeAssistant, data_source: DataSource
) -> tuple[PriceSchedule, ...]:
    """Return fresh verified schedules, once."""
    return _pop(hass, PREFETCH_KEY, data_source)


def store_verified(
    hass: HomeAssistant, data_source: DataSource, schedules: tuple[PriceSchedule, ...]
) -> None:
    """Keep what this process already verified across a reload of the entry."""
    _store(hass, VERIFIED_KEY, data_source, schedules)


def pop_verified(
    hass: HomeAssistant, data_source: DataSource
) -> tuple[PriceSchedule, ...]:
    """Return schedules verified before a reload, once and only while fresh."""
    return _pop(hass, VERIFIED_KEY, data_source)
