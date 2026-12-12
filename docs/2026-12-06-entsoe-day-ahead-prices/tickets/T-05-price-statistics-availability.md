# T-05 - Add next price, daily statistics and tomorrow availability

Status: resolved
Epic: `entsoe-day-ahead-prices`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-03; US-05 tomorrow availability.
**Prerequisites:** T-04.
**Outcome:** Scalar entities present correct next/daily values and complete
tomorrow availability across boundary, missing-data and outage cases.
**Kind:** code.

## Acceptance criteria

1. Add next price and today's minimum, maximum and duration-weighted average
   without large schedule attributes.
2. Next means contiguous next interval, including across midnight; absent
   coverage is unavailable. Daily statistics require a complete delivery day.
3. Add tomorrow-data availability: on for a complete next Berlin day, off for
   known absent/partial publication. A cached indication during fetch failure
   remains distinguishable through refresh health.
4. Recompute scalar values and tomorrow identity at Berlin midnight using
   cached data and local timers, independently of host time zone or HTTP success.
5. Preserve signed amounts, precision, stable entity identity and proper
   unload cleanup.

## TDD behaviors and concrete evidence

Public seam: entity states and request counts with controlled time.

- Complete 24-hour fixture: first hour at 0.1 EUR/kWh, remaining 23 hours as
  quarter-hours at -0.05. Minimum -0.05, maximum 0.1, weighted mean -0.04375.
  A simple average of the 93 points would be wrong.
- Partial-day input leaves statistics unavailable; a gap leaves next price
  unavailable rather than choosing the next distant record.
- Last today's interval advances to cached tomorrow's first price at midnight.
  All daily/availability values refer to the new delivery dates, including
  DST and a Home Assistant host time zone different from Berlin.
- Valid no-data/partial publication and failed refresh produce different health
  contexts; no expiry/boundary update increases upstream request count.

Run
`python -m pytest -q tests/test_sensor.py tests/test_binary_sensor.py tests/test_refresh.py`
plus Ruff. Repeat on the integrated result.

**Expected files:** sensor/binary-sensor platform, descriptions/constants/
English text and focused entity tests.
