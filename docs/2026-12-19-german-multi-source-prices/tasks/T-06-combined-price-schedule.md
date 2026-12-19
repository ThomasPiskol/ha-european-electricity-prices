# T-06: Combined price schedule

Status: resolved

- **ID:** T-06
- **Stories:** US-08 (criteria 2, 4 and 5, domain logic only)
- **Prerequisites:** T-03

## Outcome

A pure function builds the combined price schedule from the selected sources'
schedules in source-priority order, as decided in
[ADR-0011](../../adr/0011-combine-sources-per-instant-by-source-priority.md).

## Acceptance criteria

1. For each instant, the combined price comes from the highest-priority source
   that has a price interval containing that instant.
2. Each combined interval records its data source. Where a higher source covers
   only part of a lower source's interval, the lower interval is clipped to
   the uncovered part.
3. Gaps in every source stay gaps. The result never invents prices.
4. Whether the combined schedule covers a whole delivery day can be determined,
   for tomorrow-data availability.
5. The function does no I/O and does not depend on refresh health.

## Seams under test

- The combine function only: catches priority, gap filling, clipping across
  mixed 15- and 60-minute resolutions, daylight-saving days and an empty
  input. Misses entity wiring (T-08).

## Verification

Worked examples with literal expected intervals:

- ENTSO-E > SMARD > Energy-Charts, with ENTSO-E and SMARD missing the present
  instant: the price comes from Energy-Charts.
- SMARD has nulls today and a complete tomorrow, and Energy-Charts has both
  days: today comes from Energy-Charts and tomorrow from SMARD.
- A 60-minute lower-priority interval partly covered by 15-minute
  higher-priority intervals.
- Tomorrow is covered only by combining two partial sources.

## Definition of done

See the [shared definition of done](../tasks.md#shared-definition-of-done).
