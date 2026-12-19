# T-04 - Add the price breakdown to price records

Status: resolved
Epic: `dynamic-tariff`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-03.
**Prerequisites:** T-03.
**Outcome:** Every price record and the current price sensor expose the
price breakdown.
**Kind:** code.

## Acceptance criteria

1. Each record in the price horizon sensor's `prices` attribute and in the
   `get_prices` response contains:
   - `start` and `end`, unchanged;
   - `price`: the dynamic tariff;
   - `day_ahead_price`;
   - `surcharges`: a mapping of surcharge name to amount, in configured
     order.

   All values are in EUR/kWh, rounded to 6 decimal places.
2. The current price sensor has `day_ahead_price` and `surcharges` attributes
   for its interval, next to `auction`. They are absent when no current
   interval exists, because the sensor is then unavailable.
3. The `prices` attribute stays in `_unrecorded_attributes`.
   - The size of the current price sensor's new attributes with 20 surcharges
     is measured.
   - If they could exceed the recorder's 16 KB limit, they are unrecorded too.
   - The report records the measurement.
4. With no surcharges, `surcharges` is `{}` and `price` equals
   `day_ahead_price`.
5. The `get_prices` description in `services.yaml` and both translations
   describe the new fields.
6. The new `day_ahead_price` and `surcharges` attributes have translated
   names in both translation files, under `state_attributes`.

## TDD behaviors and concrete evidence

Seams S2 and S5.

- Record shape with three surcharges against the T-01 worked example.
- `day_ahead_price` plus the surcharge amounts equals `price` within rounding.
- No surcharges.
- A negative interval.
- Current price attributes.
- Unrecorded attributes.

Run `python -m pytest -q tests/test_sensor.py tests/test_services.py` plus
Ruff, then the full suite.

**Expected files:** `price_stats.py` (`interval_data`), `sensor.py`,
`services.py`, `services.yaml`, the translations, `tests/test_sensor.py` and
`tests/test_services.py`.
