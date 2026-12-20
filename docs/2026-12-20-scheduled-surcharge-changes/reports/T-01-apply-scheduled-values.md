# T-01 report: Apply scheduled values per price interval

## Changes

- `tariff.py`:
  - New `ScheduledValue(effective_date, value)`. `Surcharge` gained
    `schedule: tuple[ScheduledValue, ...] = ()`, sorted by effective date, and
    `value_at(instant)`: the latest scheduled value whose effective date is on
    or before the instant's Europe/Berlin date, else the base value. Comparing
    the Berlin calendar date is the same as comparing with 00:00 Europe/Berlin,
    so it is correct on daylight-saving days.
  - `price_breakdown(day_ahead_price, surcharges, at=None)` uses each
    surcharge's value at `at`. Without `at` it uses the base values, which
    keeps the existing direct callers and tests unchanged.
  - `surcharges_to_options` writes `schedule` (sorted, ISO dates, exact decimal
    strings) only for a surcharge that has scheduled values, so options without
    them are written exactly as before. The base `value` is unchanged.
  - `surcharges_from_options` reads an optional `schedule`. New
    `SurchargeProblem` members, each reported with the surcharge's index:
    `DUPLICATE_EFFECTIVE_DATE`, `TOO_MANY_SCHEDULED_VALUES` (more than
    `MAX_SCHEDULED_VALUES` = 10), `INVALID_EFFECTIVE_DATE` (not a `YYYY-MM-DD`
    string or not a real date). An invalid value is `INVALID_VALUE`, and a
    percentage outside -100 % to 1000 % is `PERCENTAGE_OUT_OF_RANGE`, as for
    the base value. A non-list `schedule` or an item without `effective_date`
    and `value` is `MALFORMED`. An empty `schedule` equals no `schedule`.
- `price_stats.py` (`breakdown_data`, `today_statistics`) and `sensor.py`
  (`DynamicTariffSensor._tariff`) pass `interval.start`. That covers the
  current and next price, the daily statistics, the price horizon `prices`,
  the price-schedule service, the chart card data (which reads the horizon) and
  the preview (which calls `breakdown_data`).
- `config_flow.py`: `surcharges_with` keeps the stored `schedule` of the
  surcharge being edited. The current form cannot edit scheduled values, so
  without this an edit would silently delete them. T-02 replaces the form.
- Reload (criterion 7): `OptionsFlowWithReload` reloads the entry whenever the
  options a flow stores differ, scheduled values included, and
  `_settings_changed` compares the loaded `Surcharge` objects, which now
  include the schedule. No code change was needed.

## Tests

- `tests/test_tariff.py`: effective value before, at and after two effective
  dates at 00:00 Europe/Berlin; the boundary on the spring and autumn
  daylight-saving days; a scheduled percentage on a subtotal (0.10 × 1.19 =
  0.119, then 0.10 × 1.07 = 0.107); a scheduled value of 0; options round trip
  through JSON with sorting; empty `schedule`; each rejection of criterion 3
  with the surcharge index; the limits (10 scheduled values, -100 %, 1000 %).
- `tests/test_sensor.py`: current and next price across 2026-12-08 (0.17 then
  0.12); daily statistics on the day a +150 % margin takes effect (0.01, 0.125,
  0.061667); price horizon `prices` across the spring daylight-saving day
  2027-03-28 (24 records at 0.07, then 23 at 0.02) with current and next price.
- `tests/test_services.py`: the price-schedule response for today (0.07 levy,
  tariff 0.17) and tomorrow (0.02 levy, tariff 0.12).
- `tests/test_lifecycle.py`: a scheduled value added to stored options
  reprices the cached intervals after a reload, with no upstream request.
- `tests/test_config_flow.py`: editing a surcharge keeps its scheduled values.
- Expected values are worked by hand in the test docstrings and comments.

## Commands

- `scripts/lint`: no changes, all checks passed.
- `python -m pytest -q`: 453 passed.

## Deviations and open points

- Criterion 7 is not tested end to end through the options flow. In this task
  the flow cannot store a change of scheduled values only, so the lifecycle test
  updates the options and reloads explicitly. T-02's list form is the first way
  to store such a change; its options-flow tests should assert the reload.
- `price_breakdown`'s `at` is optional so existing callers and tests stay
  unchanged. Every production caller passes the interval start.
