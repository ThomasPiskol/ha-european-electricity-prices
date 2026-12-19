# Combine data sources per instant by source priority

Status: accepted on 2026-12-19.

The integration retrieves DE-LU day-ahead prices from up to three data sources:
ENTSO-E, SMARD and Energy-Charts. For DE-LU they publish the same SDAC result
along one chain (ENTSO-E to SMARD to Energy-Charts), so they differ in
availability and timing, not in price. The combined price schedule takes, for
each instant, the price of the highest-priority selected source that holds a
known price interval containing that instant. Different intervals, even within
one delivery day, may come from different sources, and each interval records
its source.

A source "has a value" whenever it holds such an interval, whether freshly
fetched or restored from cache, regardless of its refresh health
([ADR-0001](0001-separate-price-validity-from-refresh-health.md)). Missing
values, such as SMARD's nulls, are gaps, never zero prices. Refresh health is
reported per source only; each source refreshes independently under
[ADR-0003](0003-refresh-around-expected-publication-time.md).

## Considered options

- **Whole delivery day from one source.** This keeps a day single-sourced but
  loses coverage. On 2026-12-19 SMARD had no prices for that day but a complete
  next day, while Energy-Charts had both.
- **Whole schedule from one source.** This loses even more coverage, with no
  gain, since the prices are identical.
