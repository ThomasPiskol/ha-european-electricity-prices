"""Shared Home Assistant fixtures with a controllable upstream and clock."""

from __future__ import annotations

import threading
from contextlib import ExitStack
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.german_electricity_prices.const import (
    CONF_SECURITY_TOKEN,
    DOMAIN,
)
from custom_components.german_electricity_prices.energy_charts_client import (
    EnergyChartsPriceClient,
)
from custom_components.german_electricity_prices.price_client import (
    EntsoePriceClient,
)
from custom_components.german_electricity_prices.price_models import (
    DE_LU,
    BiddingZone,
    PriceInterval,
    PriceSchedule,
    ScheduleStatus,
)
from custom_components.german_electricity_prices.price_source import DataSource
from custom_components.german_electricity_prices.smard_client import SmardPriceClient

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Generator

    from freezegun.api import FrozenDateTimeFactory
    from homeassistant.core import HomeAssistant

START = datetime(2026, 12, 7, 12, 30, tzinfo=UTC)
TODAY = date(2026, 12, 7)
TOMORROW = date(2026, 12, 8)
TOKEN = "synthetic-secret"  # noqa: S105 -- Synthetic credential, never sent externally.


def day_schedule(
    day: date,
    price: str = "0.10",
    status: ScheduleStatus = ScheduleStatus.COMPLETE,
) -> PriceSchedule:
    """Create a synthetic hourly schedule: complete, partial (14 h) or no data."""
    start = datetime.combine(day, time.min, DE_LU.timezone).astimezone(UTC)
    end = datetime.combine(
        day + timedelta(days=1), time.min, DE_LU.timezone
    ).astimezone(UTC)
    hours = {
        ScheduleStatus.COMPLETE: 24,
        ScheduleStatus.PARTIAL: 14,
        ScheduleStatus.NO_DATA: 0,
    }[status]
    intervals = tuple(
        PriceInterval(
            start + timedelta(hours=hour),
            start + timedelta(hours=hour + 1),
            Decimal(price),
        )
        for hour in range(hours)
    )
    return PriceSchedule(
        DE_LU,
        day,
        start,
        end,
        None if status is ScheduleStatus.NO_DATA else "EUR",
        status,
        intervals,
    )


class FakeUpstream:
    """Scripted price source: one outcome per delivery day."""

    attribution = "Scripted attribution"

    def __init__(self, data_source: DataSource = DataSource.ENTSOE) -> None:
        """Start with both days published and no recorded calls."""
        self.data_source = data_source
        self.responses: dict[date, PriceSchedule | Exception] = {
            TODAY: day_schedule(TODAY),
            TOMORROW: day_schedule(TOMORROW),
        }
        self.default: Exception | None = None
        self.calls: list[date] = []

    def fail_all(self, error: Exception) -> None:
        """Make every requested day fail with the same error."""
        self.responses.clear()
        self.default = error

    async def async_fetch_day(self, _zone: BiddingZone, day: date) -> PriceSchedule:
        """Record the request and play back the scripted outcome."""
        self.calls.append(day)
        result = self.responses.get(day, self.default or day_schedule(day))
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture(autouse=True)
def _enable_integration(enable_custom_integrations: None) -> None:
    """Allow the custom component in every test."""


@pytest.fixture
def clock(freezer: FrozenDateTimeFactory) -> FrozenDateTimeFactory:
    """Freeze time at a Berlin afternoon, after SDAC publication."""
    freezer.move_to(START)
    return freezer


@pytest.fixture
def sources(
    clock: FrozenDateTimeFactory,  # noqa: ARG001
) -> Generator[dict[DataSource, FakeUpstream]]:
    """Replace the request boundary of every data source with a scripted one."""
    fakes = {source: FakeUpstream(source) for source in DataSource}
    clients = {
        DataSource.ENTSOE: EntsoePriceClient,
        DataSource.SMARD: SmardPriceClient,
        DataSource.ENERGY_CHARTS: EnergyChartsPriceClient,
    }

    def scripted(source: DataSource) -> Callable[..., Awaitable[PriceSchedule]]:
        async def fetch_day(
            _client: object, zone: BiddingZone, day: date
        ) -> PriceSchedule:
            return await fakes[source].async_fetch_day(zone, day)

        return fetch_day

    with ExitStack() as stack:
        for source, client in clients.items():
            stack.enter_context(
                patch.object(client, "async_fetch_day", scripted(source))
            )
        yield fakes


@pytest.fixture
def upstream(sources: dict[DataSource, FakeUpstream]) -> FakeUpstream:
    """Provide the scripted ENTSO-E source."""
    return sources[DataSource.ENTSOE]


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Provide an unloaded entry for the DE-LU market."""
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DE_LU.eic,
        data={CONF_SECURITY_TOKEN: TOKEN},
    )
    config_entry.add_to_hass(hass)
    return config_entry


async def setup_entry(hass: HomeAssistant, entry: MockConfigEntry) -> ConfigEntryState:
    """Set up the entry and settle all tasks."""
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry.state


async def advance(
    hass: HomeAssistant, clock: FrozenDateTimeFactory, delta: timedelta
) -> None:
    """Move the clock, fire due timers and settle all tasks."""
    clock.tick(delta)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def wait_until_loaded(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Wait for a setup that is still doing executor work to finish."""
    # async_block_till_done ignores executor work, so a setup first reaching its
    # platforms late can still be running when it returns.
    for _ in range(500):
        await hass.async_block_till_done()
        if entry.state is not ConfigEntryState.SETUP_IN_PROGRESS:
            return
        await hass.async_add_executor_job(threading.Event().wait, 0.01)
