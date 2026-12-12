"""Verify current-price interval behavior."""

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

from freezegun import freeze_time

from custom_components.grid_price.price_models import (
    DE_LU,
    PriceInterval,
    PriceSchedule,
    ScheduleStatus,
)
from custom_components.grid_price.sensor import PRICE_DESCRIPTION, GridPriceSensor


def test_sensor_switches_at_exact_interval_boundary() -> None:
    """The current sensor advances at the end/start boundary without a fetch."""
    start = datetime(2026, 12, 6, 23, tzinfo=UTC)
    first_end = datetime(2026, 12, 7, 0, tzinfo=UTC)
    first = PriceInterval(start, first_end, Decimal("0.10"))
    next_start = first_end
    next_interval = PriceInterval(
        next_start, next_start.replace(hour=1), Decimal("0.20")
    )
    schedule = PriceSchedule(
        DE_LU,
        start.astimezone(DE_LU.timezone).date(),
        start,
        start.replace(hour=23),
        "EUR",
        ScheduleStatus.COMPLETE,
        (first, next_interval),
    )
    entry = SimpleNamespace(entry_id="entry", unique_id=DE_LU.eic, domain="grid_price")
    coordinator = SimpleNamespace(config_entry=entry, data=(schedule,))

    sensor = GridPriceSensor(coordinator, PRICE_DESCRIPTION)

    with freeze_time("2026-12-07T00:00:00Z"):
        assert sensor.native_value == 0.20

    with freeze_time("2026-12-07T01:00:00Z"):
        assert sensor.native_value is None
