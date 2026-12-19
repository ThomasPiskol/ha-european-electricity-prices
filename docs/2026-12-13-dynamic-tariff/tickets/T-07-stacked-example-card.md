# T-07 - Stack the breakdown in the example card

Status: resolved
Epic: `dynamic-tariff`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-05.
**Prerequisites:** T-04.
**Outcome:** The shipped example card shows each interval's day-ahead price
and all surcharges stacked, with the dynamic tariff line on top.
**Kind:** code (example and documentation, checked by an existing test).

## Acceptance criteria

1. `examples/apexcharts-price-chart.yaml` sets `stacked: true` and has three
   series, all in ct/kWh:
   - a "Day-ahead price" column from `day_ahead_price`, keeping the red color
     for negative values;
   - an "All surcharges" column from `price - day_ahead_price`;
   - a "Dynamic tariff" line from `price` with `curve: stepline`.

   It keeps the 48 h span, the "now" marker and the current price in the
   header.
2. The header-only current price series does not stack with the dynamic
   tariff line. Check this in the rendered card; if it does stack, fix the
   card, for example with a separate Y axis.
3. With no surcharges, the card renders a zero "All surcharges" column and a
   line that matches the day-ahead price columns.
4. The README embeds the same YAML and states that apexcharts-card v3.0.0 or
   later is required (revised from v2.3.0 on 2026-12-13, see the approval
   record in [tickets.md](../tickets.md)). It also shows the pattern for one
   column per named surcharge:

   ```js
   p.surcharges["Name"] * 100
   ```

5. `tests/test_example_card.py` passes: the README matches verbatim, the YAML
   is valid and only default entity IDs are used.

## TDD behaviors and concrete evidence

Seam S6, plus rendering checks with screenshots in the devcontainer on
apexcharts-card v3.0.0. Cover three cases:

- with surcharges;
- a negative day-ahead interval;
- no surcharges.

Run `python -m pytest -q tests/test_example_card.py` plus Ruff.

**Expected files:** `examples/apexcharts-price-chart.yaml` and `README.md`
(the chart section only).
