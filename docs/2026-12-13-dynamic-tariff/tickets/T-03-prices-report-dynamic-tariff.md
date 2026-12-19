# T-03 - Report the dynamic tariff on the price sensors

Status: resolved
Epic: `dynamic-tariff`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-02.
**Prerequisites:** T-01, T-10.
**Outcome:** The current, next and daily statistic price sensors report the
dynamic tariff from the entry's configured surcharges.
**Kind:** code.

## Acceptance criteria

1. The current, next and daily minimum, maximum and average sensors report
   the dynamic tariff in EUR/kWh, rounded to 6 decimal places.
   - The daily average stays weighted by interval duration.
   - Minimum and maximum are taken over the intervals' dynamic tariffs.
2. With no surcharges, every sensor reports exactly what it reported before
   this epic. The existing sensor tests pass unchanged.
3. After the entry's surcharge options change and the entry reloads:
   - all cached intervals, including earlier ones of today, are recalculated;
   - ENTSO-E is not contacted;
   - the cache still holds only day-ahead prices.
4. Entity IDs, names, units, state classes and availability rules are
   unchanged.
5. The `prices` attribute and `get_prices` are changed in T-04, not here.

## TDD behaviors and concrete evidence

Seam S2, with options set on the `MockConfigEntry` and cached schedules from
`conftest.day_schedule`.

- Current and next price with the worked example from T-01.
- Daily statistics with intervals whose order changes under a percentage.
- A negative day-ahead interval.
- Rounding to 6 decimal places.
- No surcharges.
- A reload after an options update, asserting new states and no client
  request.

Run `python -m pytest -q tests/test_sensor.py tests/test_lifecycle.py` plus
Ruff, then the full suite.

**Expected files:** `sensor.py`, `price_stats.py` or the calculation module,
`data.py` (reading surcharges from options), and `tests/test_sensor.py`.
