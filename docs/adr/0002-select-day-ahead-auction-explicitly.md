# Select the day-ahead auction explicitly

Status: superseded by [ADR-0010](0010-sdac-only.md); accepted on 2026-12-12.

ENTSO-E publishes DE-LU day-ahead prices for two auctions: SDAC as sequence 1
and EXAA as sequence 2. An unfiltered request returns both, with different
prices for the same intervals. The operator selects one day-ahead auction per
entry, defaulting to SDAC. Each request asks only for that auction's sequence,
and any returned series from another sequence is rejected as invalid. A missing
selected auction is reported as missing data and never filled from the other
auction.

This supersedes the research proposal to fail on conflicting series until an
authoritative selector was found. ENTSO-E's own description of the sequences is
that selector. Merging, averaging or picking the first series would produce
prices from no real auction. See the
[research](../2026-12-06-entsoe-day-ahead-prices/research.md) evidence gap.
