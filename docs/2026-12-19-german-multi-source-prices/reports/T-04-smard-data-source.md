# T-04 report: SMARD data source

## Changes

- New `smard_client.py` with `SmardPriceClient(session)`, a `PriceSource`:
  `data_source = DataSource.SMARD`, `attribution = "Data: Bundesnetzagentur |
  SMARD.de, CC BY 4.0"`, `async_fetch_day(zone, day)`. No other file in
  `custom_components/` changed; the source is not wired into setup or the
  config flow (T-07, T-08).
- Flow: read `index_quarterhour.json` (filter 4169, DE-LU), pick the weekly
  file(s) that hold the first and last quarter hour of the delivery day (the
  index entry at or before the instant), read them, and keep the rows inside the
  day. Millisecond timestamps throughout.
- Prices are parsed as `Decimal` (no float) and shifted exactly from EUR/MWh to
  EUR/kWh (`100.0` becomes `0.1000`). Negative prices are kept.
- Null and absent rows are gaps. All 92/96/100 slots known: `COMPLETE`; some:
  `PARTIAL` (zone currency, intervals only for known slots); none: `NO_DATA`
  (`currency=None`, no intervals), the same model the ENTSO-E client uses.
- Errors (all `PriceSourceError` subclasses, no upstream content in messages):
  5xx `PriceServerError`; other non-200 (404, 429, 3xx, redirects are not
  followed) `PriceRequestError`; timeout or `aiohttp.ClientError`
  `PriceCommunicationError`; malformed JSON, unexpected index or weekly
  structure, non-numeric/boolean/non-finite prices, misaligned timestamps,
  responses over 5 MiB, and a missing index entry `PriceInvalidDataError`;
  duplicate timestamps `PriceAmbiguousDataError`.
- Fixtures in `tests/fixtures/smard/` (synthetic prices: slot *i* of a day is
  `100 + 0.25 * i` EUR/MWh, slot 3 is `-5.5`; generated once with a throwaway
  script that is not committed): `index.json`, `index_split.json`,
  `index_before.json`, `week_2026-12-14.json` (14th complete, 15th with 8 nulls,
  16th all null), `week_2026-10-19.json` (100 slots), `week_2027-03-22.json`
  (92 slots), `week_split_first.json`, `week_split_second.json`,
  `week_malformed.json`. Weekly files hold only the rows a test needs, not 672.

## Tests

`tests/test_smard_client.py` (31 cases), only at `async_fetch_day` with
`aioclient_mock`, built in vertical slices (red first each time):

1. complete day: 96 intervals, UTC bounds, literal EUR/kWh values incl. the
   negative one, identity and attribution;
2. nulls: 88 intervals with the gap visible, `PARTIAL`; all-null day `NO_DATA`;
3. a day spanning two weekly files: both fetched in order, 96 intervals;
4. DST days 2026-10-25 (100) and 2027-03-28 (92);
5. HTTP 404/500/503 on index and on weekly file, timeouts and connection
   errors on both, malformed JSON, eight unexpected weekly shapes, three
   unexpected index shapes;
6. missing index entry (day before the first entry; day beyond the last week).

Expected values are literals from the fixture formula, not recomputed.

## Commands and results

- Baseline `python -m pytest -q`: 258 passed.
- `python -m pytest -q`: 289 passed.
- `python -m ruff check .`: all checks passed.
- `python -m ruff format . --check`: 191 files already formatted.

## Live shape observed (one public `curl` session, 2026-12-19)

- Index: `{"timestamps": [ms, ...]}`, 429 entries from 2018-09-30T22:00Z to
  2026-12-13T23:00Z, each Monday 00:00 Berlin; no other keys.
- Weekly file: `{"meta_data": {"version": 1, "created": <ms>}, "series":
  [[ms, EUR/MWh], ...]}` with exactly 672 pairs (7 x 96), prices as JSON
  numbers with up to two decimals. Unpublished slots of the current week are
  `[ms, null]` (96 trailing nulls for 2026-12-20). A nonexistent file returns
  HTTP 404.
- No fixture was copied from the live data.

## Deviations and open points

- **Missing index entry is an error, not `NO_DATA`.** The task says so, so a
  day beyond the newest indexed week raises `PriceInvalidDataError`. If SMARD
  only adds next Monday's file after publication on Sunday, the source will
  report failed refresh health on Sunday before ~13:00 rather than "missing".
  T-11's live check should confirm; mapping it to `NO_DATA` is a small change.
- The two-file case cannot occur in the live layout (weeks begin at local
  Monday midnight, so a day is always in one file). The fixture uses a
  synthetic noon boundary to prove the client reads every covering file.
- A week covers at most 7 days + 1 h after its index entry (DST); beyond that
  the index is treated as lacking the day.
- HTTP 429 is a `PriceRequestError` (no `Retry-After` handling); the task asks
  for none for SMARD.
- Requests for the index and each weekly file are sequential and uncached; the
  index is re-read per day fetched.
