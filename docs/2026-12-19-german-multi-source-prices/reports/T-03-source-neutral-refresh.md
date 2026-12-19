# T-03 report: Source-neutral refresh per data source

## Changes

- New `price_source.py` (the only thing T-04 and T-05 must know):
  - `DataSource` (`StrEnum`: `ENTSOE`, `SMARD`, `ENERGY_CHARTS`, values
    `entsoe`, `smard`, `energy_charts`). `SOURCE_PRIORITY` is the declaration
    order, the fixed source priority until T-09.
  - `PriceSource` (`Protocol`): read-only `data_source: DataSource`,
    `attribution: str`, and `async_fetch_day(zone: BiddingZone, day: date) ->
    PriceSchedule`. It must raise `PriceSourceError` subclasses only.
  - Error hierarchy: `PriceSourceError` is the base of `PriceRequestError`,
    `PriceInvalidDataError` (with subclass `PriceAmbiguousDataError`),
    `PriceAuthenticationError`, `PriceCommunicationError`, `PriceServerError`
    and `PriceRateLimitError(retry_after_seconds)`.
- ENTSO-E client: raises the neutral hierarchy; the `Entso*Error` classes are
  gone. `EntsoePriceClient` has `data_source = DataSource.ENTSOE` and
  `attribution` (text unchanged: "Source: ENTSO-E Transparency Platform", moved
  from `const.ATTRIBUTION`). `async_fetch_days` returns `PriceSourceError`
  outcomes. The config flow maps the neutral errors to the same form errors.
- `refresh.py`: `classify`, `worst_failure`, `RetryState.defer_rate_limit` use
  only the neutral hierarchy.
- Coordinator: `ElectricityPricesDataUpdateCoordinator(hass, config_entry,
  source, cache, retry)` serves exactly one `PriceSource`; it exposes
  `data_source` and `attribution`. Reauth (and the setup `ConfigEntryAuthFailed`)
  happens only for an authentication failure of the ENTSO-E source; any other
  source's authentication failure is reported as category `authentication` and
  retried hourly like unusable data.
- Per entry and source: `PriceCache(hass, entry_id, data_source)` stores in
  `.storage/german_electricity_prices.<entry id>.<source>`;
  `entry_retry_state(hass, entry, data_source)`, `store_/pop_prefetched` and
  `store_/pop_verified` are keyed by source. The old entry-wide cache file is
  not read; `async_remove_caches` deletes every source's cache and the legacy
  file when the entry is removed.
- Runtime data: `ElectricityPricesData.coordinators` holds the coordinators in
  source-priority order (`__init__._price_sources` sorts by `SOURCE_PRIORITY`;
  today only ENTSO-E is configured). The `client` field is gone. A
  `coordinator` property returns the first coordinator, so entities, services
  and the preview use it until T-08. Entities take their attribution from
  `coordinator.attribution`.
- Docs: README (storage file), GLOSSARY (data source and refresh health are per
  source), CONTRIBUTING (scripted source and error hierarchy). Operator-visible
  behavior is otherwise unchanged.

## Tests

- `tests/test_data_sources.py` (new, at the coordinator seam with scripted
  `FakeUpstream` sources of different data sources):
  - each source keeps its own prices and stored cache;
  - a rate-limited source backs off alone while another keeps polling;
  - only an ENTSO-E authentication failure starts reauth (mutation-checked: it
    fails if any source may start reauth).
- `tests/test_lifecycle.py`: setup creates the ENTSO-E coordinator, the first
  coordinator serves the entities and carries the attribution; storage keys now
  include the source (red first: key mismatch).
- `conftest.py`: `FakeUpstream` now implements `PriceSource`
  (`async_fetch_day(zone, day)`, `data_source`, `attribution`); the `upstream`
  fixture still patches the ENTSO-E client boundary.
- Existing coordinator, lifecycle, refresh, sensor, services, config flow and
  client tests moved to the neutral error names. The refresh tests were red
  first (`ImportError` on `price_source`).

## Commands run

- Baseline `python -m pytest -q`: 254 passed.
- `python -m pytest -q`: 258 passed.
- `python -m ruff check .`: all checks passed.
- `python -m ruff format . --check`: 188 files already formatted.

## Deviations and open points

- The attribution text of ENTSO-E stays "Source: ENTSO-E Transparency
  Platform" (behavior unchanged). The epic wants "Data: ENTSO-E Transparency
  Platform"; changing it, and the README mentions, belongs to T-08.
- Setup runs each coordinator's first refresh in sequence, and a failing first
  refresh fails the entry as before. That is right for one source; T-07/T-08
  must decide how setup behaves when one of several sources fails.
- The old entry-wide cache file is left in `.storage` until the entry is
  removed (the epic allows dropping the ENTSO-E cache).
- No test covers the source ordering in `_price_sources`: only ENTSO-E can be
  configured today (T-07/T-09 add the selection and its test).
- The coordinator's log messages do not yet name their data source.
