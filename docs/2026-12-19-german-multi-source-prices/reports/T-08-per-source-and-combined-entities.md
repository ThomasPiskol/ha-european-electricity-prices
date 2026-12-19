# T-08 report: Per-source and combined entities

## Changes

- **Entity base** (`entity.py`): `ElectricityPricesEntity(entry, description,
  data_source=None)` replaces the coordinator-bound base. Without a data source
  it is a *combined* entity: it listens to **every** coordinator and reads
  `entry.runtime_data.combined_schedules`. With a data source it reads only that
  source's coordinator. `entity_unique_id(entry, key, data_source=None)` adds
  the source for per-source entities. `ElectricityPricesScheduleEntity` keeps
  the boundary timer (`next_change`) but computes it from the entity's own
  schedules. Availability stays independent of refresh health (ADR-0001).
- **Combined schedule** (`data.py`): `ElectricityPricesData.combined_schedules`
  calls `combine_schedules` with the coordinators' data in priority order, and
  recomputes only when a coordinator's schedules changed (state writes of
  eight entities share one result). `coordinator` (first coordinator) remains
  for services (see T-10 below).
- **Sensors** (`sensor.py`): combined current price, next price, three daily
  statistics and price horizon (names and keys unchanged). Per data source:
  current price, price horizon, refresh status, last successful refresh. The
  classes are shared; `ElectricityPricesSensor` is now `CurrentPriceSensor`.
  Combined current and next price carry `data_source`; a source's own
  sensors do not. A source's own current price has no `state_class` (only the
  combined one feeds long-term statistics).
- **Binary sensor**: tomorrow-data availability reads the combined schedule.
- **`data_source` per interval**: `price_stats.interval_data` adds
  `data_source` for a `CombinedPriceInterval`, so the combined price horizon's
  `prices` attribute has it (and `get_prices` will have it as soon as T-10
  passes it a combined schedule).
- **Attribution**: each entity has its source's attribution; the combined
  entities list those of all selected sources in priority order, joined by
  `"; "`. The ENTSO-E text is now "Data: ENTSO-E Transparency Platform"
  (`price_client.ATTRIBUTION`). SMARD and Energy-Charts texts are unchanged.
- **Naming**: `DataSource.display_name` ("ENTSO-E", "SMARD", "Energy-Charts")
  fills the `{data_source}` translation placeholder, so a source's entities
  read "SMARD current price" / "SMARD aktueller Preis". Translations (`en.json`,
  `de.json`): new `source_current_price` and `source_price_horizon`;
  `refresh_status` and `last_successful_refresh` now carry `{data_source}`;
  `data_source` attribute names; refresh `error_category` texts no longer name
  ENTSO-E (they apply to any source).
- **T-07 open point (f)**: entities no longer follow `coordinators[0]`, so a
  failing highest-priority source does not make anything unavailable.
- **Preview** (`preview.py`): the surcharge preview reads the combined schedule
  (one-line change), so it no longer depends on the first coordinator.
- **Docs**: README (Entities: combined and per-source tables, attribution,
  availability, troubleshooting), GLOSSARY (data source entities, combined
  entities), CONTRIBUTING (testing entities).
  ADR-0004 is **not** edited; T-11 must record that each interval of the
  combined schedule attribute carries `data_source`, and that the price horizon
  and current price now exist once per source too.

## Entities of an entry (English system, all three sources)

Combined (unique ID `<entry id>-<unique id>-<key>`):

| Entity ID | Key |
|---|---|
| `sensor.german_electricity_prices_current_price` | `current_price` |
| `sensor.german_electricity_prices_next_price` | `next_price` |
| `sensor.german_electricity_prices_minimum_price_today` | `today_minimum_price` |
| `sensor.german_electricity_prices_maximum_price_today` | `today_maximum_price` |
| `sensor.german_electricity_prices_average_price_today` | `today_average_price` |
| `sensor.german_electricity_prices_price_horizon` | `price_horizon` |
| `binary_sensor.german_electricity_prices_tomorrow_data_available` | `tomorrow_data_available` |

Per source `<s>` in `entso_e`, `smard`, `energy_charts` (unique ID
`<entry id>-<unique id>-<source value>-<key>` with source value `entsoe`,
`smard`, `energy_charts`):

| Entity ID | Key |
|---|---|
| `sensor.german_electricity_prices_<s>_current_price` | `current_price` |
| `sensor.german_electricity_prices_<s>_price_horizon` | `price_horizon` |
| `sensor.german_electricity_prices_<s>_refresh_status` (diagnostic) | `refresh_status` |
| `sensor.german_electricity_prices_<s>_last_successful_refresh` (diagnostic) | `last_successful_refresh` |

The combined `refresh_status` / `last_successful_refresh` entities are gone.
Translation keys: `current_price`, `next_price`, `today_*_price`,
`price_horizon`, `tomorrow_data_available` (combined); `source_current_price`,
`source_price_horizon`, `refresh_status`, `last_successful_refresh`
(per source, names with `{data_source}`).

## Tests

All new tests are in `tests/test_source_entities.py` (15), through
`hass.states` and the registries with the `sources` fixture:

- SMARD-only entry: "SMARD current price", value, SMARD attribution (red first:
  entity did not exist).
- US-08 example: ENTSO-E and SMARD lack the present interval, Energy-Charts has
  it: combined current price 0.3 with `data_source: energy_charts`, next price
  from ENTSO-E; the ENTSO-E and SMARD current prices are unavailable.
- ENTSO-E fails while SMARD succeeds: ENTSO-E refresh status `error`
  (`communication`), SMARD `ok`; combined current price from SMARD.
- Tomorrow-data availability on when two partial sources together cover
  tomorrow, off when a gap remains.
- Entity IDs and names of a new entry in English (full list above); one device
  "German Electricity Prices" with all entities; unique IDs with source keys;
  German names of a source's entities; no combined refresh entities.
- Attribution of every per-source entity, and the combined entities listing
  all three.
- Combined `prices` intervals carry `data_source`; a source's own do not and
  omit the interval it lacks.
- The combination follows ENTSO-E recovering, and a lower source (SMARD)
  filling a gap (mutation-checked: listening only to the first coordinator
  fails it), and switches source at an interval boundary without a fetch
  (mutation-checked: disabling the boundary timer fails it).
- Known prices of a failing source still feed the combination (ADR-0001).
- Every price entity, per source and combined (states and `prices` attributes),
  reports the dynamic tariff with surcharges: 0.0841 + 12 ct + 2.05 ct + 19 %
  VAT = 0.267274 EUR/kWh.

Existing tests adapted: refresh-status/last-refresh entity IDs now
`..._entso_e_...`; the ENTSO-E attribution text; `data_source` in expected
`prices` records; the SMARD+Energy-Charts selection test asserts that the
combined attribution contains SMARD's; the old direct-construction unit test
`test_sensor_switches_at_exact_interval_boundary` was removed (its behavior is
covered through `hass.states` by the rollover and boundary tests);
`test_translations` also checks the new attribute names.

TDD note: slice 1 (named SMARD current price) and the first behavior tests
(US-08, failing source, tomorrow availability) were red before the
implementation, which was then written as one architectural change (entity
base, combined schedule, sensors); the remaining tests were added afterwards
and were green on first run except where noted by the mutation checks.

## Commands and results

- Baseline `python -m pytest -q`: 374 passed.
- `python -m pytest -q`: 389 passed.
- `python -m ruff check .`: all checks passed.
- `python -m ruff format . --check`: 201 files already formatted.

## Deviations and open points

- Services (`get_prices`, `get_chart_card`) are unchanged: `get_prices` still
  reads `runtime_data.coordinator` (the first source) for schedule and refresh
  fields. With a failing or empty first source it reports that source, not the
  combination. T-10 should use `runtime_data.combined_schedules` (its intervals
  already serialize with `data_source`) and the optional `data_source` field.
  `get_chart_card` finds the combined `price_horizon` and `current_price`
  entities by their unchanged unique IDs. Only the preview was switched to the
  combined schedule.
- Entities registered by an earlier T-03..T-07 build with unique IDs
  `<entry>-<eic>-refresh_status` / `-last_successful_refresh` stay in the
  registry as orphans (no release exists, no migration written). T-09's source
  removal must delete a source's entities by the source-keyed unique IDs above.
- A source's own current price has no `state_class`; revisit if per-source
  statistics are wanted.
- The combined attribution joins texts with `"; "`; the SMARD text itself
  contains `|` and `,`.
- A source's entities are created for the sources in `runtime_data.coordinators`
  at setup, so T-09's reload after a source change creates and removes them.
- The service descriptions and `exceptions` strings still say "without
  contacting ENTSO-E" (T-10).

## Notes for T-09, T-10 and T-11

- T-09: per-source entity unique IDs are
  `entity_unique_id(entry, key, data_source)`; keys are `current_price`,
  `price_horizon`, `refresh_status`, `last_successful_refresh`.
- T-10: use `entry.runtime_data.combined_schedules` (priority order from
  `coordinators`) and `interval_data` for `data_source`; per-source schedules
  are `coordinator.data`.
- T-11: amend ADR-0004 (each interval carries `data_source`; per-source price
  horizon sensors have the unchanged shape), document the license of each
  attribution and the "; " join in the README's data-sources section.
