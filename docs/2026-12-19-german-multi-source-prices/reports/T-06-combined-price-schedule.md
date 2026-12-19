# T-06 report: Combined price schedule

## Changes

- New `custom_components/german_electricity_prices/combine.py`; no existing
  file was edited. Pure, no I/O, no knowledge of refresh health or caches.
- Public interface for T-08:
  - `combine_schedules(schedules_by_source: Mapping[DataSource,
    Sequence[PriceSchedule]]) -> tuple[PriceSchedule, ...]`. The mapping's
    **iteration order is the source priority** (highest first), so T-08 builds
    it as `{c.data_source: c.data for c in coordinators}` in priority order
    (T-09's configurable priority needs no change here). A source with no
    schedules may be omitted or map to `()`.
  - The result is one `PriceSchedule` per delivery date any source reports,
    sorted by date; empty input gives `()`. Its `status` is recomputed from the
    combined intervals: `COMPLETE` when they cover `[start, end)` of the
    delivery day without gaps (23-, 24- and 25-hour days alike), `PARTIAL`
    when some but not all, `NO_DATA` when none. `currency` is the first non-null
    currency among the sources' schedules for that day.
  - Its intervals are `CombinedPriceInterval`, a `PriceInterval` subclass with
    one extra field `data_source: DataSource`. Because the result is a plain
    tuple of `PriceSchedule`, the existing `price_stats` queries
    (`current_interval`, `next_interval`, `price_horizon`, `chart_intervals`,
    `today_statistics`, `tomorrow_is_complete`, `next_change`) work on it
    unchanged; `tomorrow_is_complete` is the whole-day coverage check for
    tomorrow-data availability, and `interval.data_source` gives the
    `data_source` attribute and each schedule entry's source.
- Rule: for each instant the highest-priority source holding an interval
  containing it wins. A lower interval partly covered by higher ones is
  clipped to the uncovered parts (possibly several pieces, each keeping the
  lower source's price and source). Gaps stay gaps; nothing is interpolated,
  merged or extended. Pieces are not merged with neighbours from the same
  source.

## Tests

`tests/test_combine.py` (11 tests, only at `combine_schedules`, literal
expected intervals, written one red-to-green slice at a time):

- empty input (no sources, sources with no schedules);
- single source passthrough recording its source (first slice, red on
  `ImportError`);
- ENTSO-E > SMARD > Energy-Charts with ENTSO-E and SMARD missing 10:00–11:00:
  the price comes from Energy-Charts (red: three-way split not produced);
- 60-minute Energy-Charts intervals clipped by 15-minute SMARD intervals,
  covering a middle cut and a head cut (red before clipping existed);
- SMARD nulls today and complete tomorrow vs Energy-Charts with both days:
  today Energy-Charts, tomorrow SMARD, both `COMPLETE` (red: status);
- tomorrow complete only by combining two partial sources;
- gaps in every source stay gaps; a day with no interval is `NO_DATA` with no
  currency;
- mapping order is the priority (swapping flips the winner);
- mixed resolutions completing a day;
- spring-forward day (23 h) complete, and fall-back day (25 h) partial with 24
  hourly intervals and complete with 25. The DST and mixed-resolution tests
  passed on first run, as characterization of the general algorithm.

Not covered here by design: cached intervals from a failing source and
SMARD null parsing. The function sees only schedules, so a restored interval is
indistinguishable from a fresh one; SMARD nulls arrive as missing intervals
(T-04).

## Commands run

- `python -m pytest -q`: 269 passed (258 before, plus 11).
- `python -m ruff check .`: all checks passed.
- `python -m ruff format . --check`: 191 files already formatted.

## Deviations and open points

- No new type was added to `price_models.py`; `CombinedPriceInterval` lives in
  `combine.py` to avoid merge conflicts with T-04 and T-05.
- Combined intervals are assigned to the delivery day by their start instant,
  and clipping runs across all days; a source interval that lies outside its
  schedule's `[start, end)` is therefore dropped from that day's result. Valid
  sources never produce one.
- Overlaps inside a single source are not resolved (verified schedules have
  none); both intervals would be kept.
- The combined schedule's `status` ignores the sources' own statuses and is
  computed from coverage only.
