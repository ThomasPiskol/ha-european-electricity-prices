# T-10 report: Services, chart card and preview

## Changes

- **`get_prices`** (`services.py`): by default it reads
  `runtime_data.combined_schedules`, so every interval carries `data_source`
  (through `interval_data`, as in the combined price horizon). The single
  refresh health is replaced by `data_sources`, the refresh health of each
  source in the response. The optional `data_source` field (a
  `vol.Coerce(DataSource)`: an unknown value fails the schema with
  `vol.Invalid`) returns that source's own `coordinator.data` and only its
  health. A known source the entry does not use raises
  `ServiceValidationError` with the translation key
  `data_source_not_selected` and the placeholder `data_source` (display name).
  A missing day still raises `no_schedule`. No data source is contacted.
- **`get_chart_card`**: no code change was needed. T-08 kept the combined
  `price_horizon` and `current_price` unique IDs (without a source), and the
  action looks them up in the entity registry. A new test pins that this holds
  when all three sources are selected. The service descriptions now say so.
- **Surcharge preview**: T-08 already switched `preview.py` to
  `combined_schedules`; a new test covers it (see below). No code change.
- **`services.yaml`**: optional `data_source` select (`translation_key:
  data_source`, options `entsoe`, `smard`, `energy_charts`; the selector
  translations already existed).
- **Strings** (`en.json`, `de.json`): `services.get_prices.fields.data_source`,
  the rewritten `get_prices` and `get_chart_card` descriptions (response
  shape, combined default, no mention of ENTSO-E), and
  `exceptions.data_source_not_selected`.
- **Docs and scripts**: README (`get_prices` section: field table, response
  example, notes; `get_chart_card` section; the automation example reads
  `data_sources` and `data_source`), `scripts/demo-drive` (prints one health
  line per source). `examples/apexcharts-price-chart.yaml` needed no change
  (it already uses the combined entities). ADR-0004 is not edited (T-11).
- `data.py`: only the docstring of the `coordinator` property (no longer "used
  by actions"; tests still use it).

## New `get_prices` response shape (for T-11's docs)

```yaml
zone: DE_LU
delivery_date: "2026-12-07"
timezone: Europe/Berlin
currency: EUR
unit: EUR/kWh
status: complete               # complete | partial | no_data (of the combined or requested schedule)
data_sources:                  # priority order; one item when `data_source` is given
  - data_source: entsoe        # entsoe | smard | energy_charts
    refresh_status: error      # ok | pending | error
    last_successful_refresh: null   # ISO 8601 UTC or null
    error_category: communication   # or null
  - data_source: smard
    refresh_status: ok
    last_successful_refresh: "2026-12-07T12:30:00+00:00"
    error_category: null
intervals:
  - start: "2026-12-06T23:00:00+00:00"
    end: "2026-12-07T00:00:00+00:00"
    price: 0.2
    day_ahead_price: 0.2
    surcharges: {}
    data_source: smard         # combined schedule only; absent with the `data_source` field
```

The top-level `refresh_status`, `last_successful_refresh` and `error_category`
are gone (breaking, no release exists). Combined `status` describes the
combination. Input: `config_entry_id`, `day`, optional `data_source`.

## Tests

All through `hass.services.async_call(..., return_response=True)` unless noted;
the existing tests were moved to the new shape.

- `tests/test_services.py` (new): default response (ENTSO-E down, SMARD
  preferred over Energy-Charts, health of all three in priority order); combined
  day mixing a partial ENTSO-E with SMARD per interval; a selected source
  (own schedule, status, health, no `data_source` on intervals); a selected
  source failing offline but serving its cache with error health; an
  unselected source (translation key, placeholder, no request); an unknown
  value fails the schema; the chart card uses the combined horizon and current
  price (registry-renamed IDs, three sources); `services.yaml` declares the
  optional field with the source options.
- `tests/test_config_flow.py`: preview uses the combined current interval
  (ENTSO-E lacks the present hour, SMARD supplies 0.0841; the preview shows
  0.2341 with a 12 ct network charge and a 3 ct previewed one).
  Mutation-checked: reading the first coordinator in `preview.py` fails it.
- `tests/test_translations.py`: the new field, the new exception, and no
  ENTSO-E in the two action descriptions, in English and German.

TDD: the shape and new-behavior tests were red first (11 failures before
`services.py` changed), then green with one implementation. The chart card
test was green on first run (T-08 behavior; guard test), and so was the
preview test, which I mutation-checked as noted.

## Commands and results

- `python -m pytest -q`: 410 passed.
- `python -m ruff check .`: all checks passed.
- `python -m ruff format . --check`: 204 files already formatted.

## Deviations and open points

- Name choice: the health list is `data_sources` (list of objects with
  `data_source`), not a mapping keyed by source, so the priority order is kept
  and the shape is the same for one source or all.
- A source's own intervals carry no `data_source` (consistent with a source's
  price horizon). Add it if consumers want one uniform shape.
- Combined `status` is `complete` as soon as the combination covers the day,
  even if no source does; documented in the README.
- ADR-0004 still describes the old single refresh health in `get_prices` and
  the single-source horizon; T-11 amends it.
