# T-05 report: Energy-Charts data source

## Changes

- New `energy_charts_client.py` with `EnergyChartsPriceClient(session)`, a
  `PriceSource` (`data_source = DataSource.ENERGY_CHARTS`, attribution "Data:
  Energy-Charts.info (Fraunhofer ISE), Bundesnetzagentur | SMARD.de, CC BY
  4.0"). It is not wired into setup or the config flow (T-07/T-08).
- `async_fetch_day(zone, day)` makes one `GET /price?bzn=DE-LU&start=<day>&end=<day>`
  (no credentials, no redirects, 30 s timeout, 5 MiB cap) and decodes it:
  - keeps only intervals starting within the Berlin delivery day (and rejects a
    kept interval that would end after the day);
  - infers the resolution (15 or 60 minutes) from the smallest spacing of the
    starts, requires every spacing to be a multiple of it, and ends each interval
    at `start + resolution`, which is the next start in a gapless series and the
    end of the resolution for the last one;
  - converts EUR/MWh to EUR/kWh exactly (`Decimal` exponent shift, floats parsed
    as `Decimal`); null prices are gaps, never zero;
  - `COMPLETE` when the known intervals cover the day without gap, `PARTIAL`
    otherwise, `NO_DATA` when no price is known (empty, all null or 404 below).
- Errors, all `PriceSourceError` subclasses with fixed messages: 429 →
  `PriceRateLimitError` (Retry-After seconds or HTTP date, minimum 60 s, the
  window of the 2 requests/minute limit; a single request per delivery day, no
  retry); 5xx → `PriceServerError`; other non-200 (incl. 3xx, 400, 401, 403) →
  `PriceRequestError`; timeout/transport → `PriceCommunicationError`; malformed
  JSON, wrong unit, mismatched/unsorted/duplicate/non-integer starts,
  non-numeric or non-finite prices, unsupported resolution, oversized body →
  `PriceInvalidDataError`.
- No shared file was changed (no `const.py` edit).

## Live shape observed (2 requests)

- `GET /price?bzn=DE-LU&start=2026-10-25&end=2026-10-25` → 200
  `application/json`: keys `license_info`, `unix_seconds` (interval starts in
  seconds, first = Berlin midnight 22:00Z), `price` (EUR/MWh numbers), `unit`
  (`"EUR / MWh"`), `deprecated`. No resolution field. 100 points, 900 s apart,
  for that fall-back day. `start == end` yields exactly that Berlin day.
- `start=end=2026-12-21` (unpublished) → **404**, `text/plain`, body `no content
  available`. The client treats exactly this answer as `NO_DATA` (the day is not
  published yet), not as an error.
- Nulls and the hourly shape were not observed live; they follow the task's
  description and are modelled in the fixtures (open point for T-11).

## Tests

`tests/test_energy_charts_client.py` (49 cases, only at `async_fetch_day` with
`aioclient_mock`) and fixtures in `tests/fixtures/energy_charts/` (live shape,
synthetic prices `50.00 + 0.25 × index` EUR/MWh, so expected values are literal
worked examples): `complete_day` (96, with one negative price),
`spring_forward_day` (92), `fall_back_day` (100), `day_with_nulls`, `hourly_day`.
Covered: values, start/end of first and last interval, DST counts and window,
nulls as gaps and `PARTIAL`, all-null and 404 as `NO_DATA`, a half-published
day, hourly resolution, neighbouring-day points dropped, one request with the
expected query, attribution/identity, 429 with Retry-After variants (seconds,
HTTP date, absent/invalid), 5xx/4xx/3xx, timeouts/transport errors, 18 malformed
shapes, oversize, unsupported zone. 429, 500 and error bodies are inline in the
tests because they carry no recorded payload worth a file.

TDD: slice 1 (complete day, identity, request) was red on the missing module,
slice 2 (DST, nulls, hourly, filtering) was red for nulls, filtering and partial
days (DST and hourly passed with the slice-1 decoder, which already derived the
resolution). The HTTP error handling and decoder validation were written with the
final module before their tests, so those tests were not seen red; instead I
mutation-checked five behaviors (unit shift, day filter, Retry-After minimum,
completeness, null skipping), each failing at least one test.

## Commands and results

- Baseline `python -m pytest -q`: 258 passed (inherited from T-03).
- `python -m pytest -q`: 307 passed.
- `python -m ruff check .`: all checks passed.
- `python -m ruff format . --check`: 191 files already formatted.

## Deviations and open points

- 404 "no content available" is `NO_DATA`, not an error, because it is the live
  answer for an unpublished day (the criteria only list HTTP errors).
- The Retry-After helper and 600 s ENTSO-E minimum are not shared: Energy-Charts
  uses a 60 s minimum matching its per-minute limit. The helper is a copy of
  `price_client._retry_after`; a shared helper is a possible follow-up once T-04
  needs one too.
- A response with exactly one point in the day is `PriceInvalidDataError`
  (resolution cannot be inferred); a half-published day normally has many.
- Whether the live API returns nulls or omits points for a partly published day,
  and the pre-2025 hourly shape, must be confirmed by T-11.
- The client is a `PriceSource` only: concurrency, per-day throttling across
  several days and the refresh schedule are the coordinator's job (one refresh
  calls `async_fetch_day` once per delivery day).
