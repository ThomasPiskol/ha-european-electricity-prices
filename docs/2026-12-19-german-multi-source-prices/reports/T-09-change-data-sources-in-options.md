# T-09 report: Change data sources in options

## Changes

- **Options menu** (`config_flow.py`, `ElectricityPricesOptionsFlow`): `Data
  sources` first, then `Source priority`, then the surcharge entries.
  `Source priority` is offered only while two or more sources are selected (as
  edit/remove/reorder surcharges appear only when there is something to change).
- **Data sources** (`data_sources` step): multi-select (list mode, the setup
  flow's selector) preselected with the current sources. Nothing selected shows
  the field error `no_data_source` and stores nothing. Sources that stay keep
  their priority; an added source ranks last. Removing a source goes through a
  `confirm_remove_sources` step (names the sources; removing is destructive,
  like the surcharge removal confirmation). Adding ENTSO-E without a stored
  token opens the `token` step, which uses the existing `async_validate` (live
  request, errors `auth`, `connection`, `rate_limit`, `invalid_data`,
  `unknown`; the fetched schedules are prefetched for the reload, as at setup).
  Nothing is stored until the token is valid. An unchanged selection stores
  nothing and reloads nothing.
- **Source priority** (`source_priority` step): same UX as reordering
  surcharges, a dropdown of the sources labelled `1. ENTSO-E`, ... and a
  `position` box from 1 to the number of sources.
- **Storage**: the selection stays in `entry.data[source_priority]` (T-07's
  choice, one list for selection and priority; the reader
  `entry_source_priority` is unchanged). `OptionsFlowWithReload` reloads only
  when the *options* change, so the flow updates `entry.data` itself, schedules
  the reload when it changed, and finishes with unchanged options. Dropping
  ENTSO-E pops `security_token`.
- **Cleanup** (`__init__.py`, `_async_remove_unselected_sources`): done at
  setup, i.e. in the reload that follows a change, while the entry is unloaded:
  for each data source not in the entry, its entities (by the source-keyed
  unique ID prefix `<entry id>-<unique id>-<source>-`) leave the entity
  registry, its cache (`PriceCache.async_remove`) is deleted and its shared
  retry state is dropped. Doing it at setup avoids a still-running coordinator
  rewriting the cache and finishes a removal an earlier reload did not. It runs
  only after `_price_sources` accepted the stored sources, so unusable stored
  data never wipes anything.
- **Reload without refetching** (`__init__.py`): `async_unload_entry` now keeps
  the verified schedules when the data sources changed too (before: only when
  the surcharges changed), so a reorder or an added source does not ask the
  other sources again.
- **Translations** (`en.json`, `de.json`): `options.step.init` (description,
  `data_sources`, `source_priority` entries), `options.step.data_sources`,
  `confirm_remove_sources`, `token`, `source_priority`, and
  `options.error.no_data_source`. Existing option errors cover the token
  validation.
- **Docs**: README (new "Change data sources and their priority", Setup
  pointer), GLOSSARY (source priority), CONTRIBUTING (where the options tests
  are).

## Tests

`tests/test_options_sources.py` (new, 8), through `hass.config_entries.options`,
the entity registry, `hass_storage` and `hass.states` after the real reload
with the `sources` fixture:

- removing SMARD: confirmation names it, its four entities and its cache are
  gone, the others stay, stored data updated;
- removing ENTSO-E deletes the stored token and its entities;
- rejecting the removal of the last source (field error, nothing changed);
- adding ENTSO-E: token step, a rejected token (`auth`) keeps the form open and
  stores nothing, a valid one adds the source last with its entities;
- adding SMARD asks nothing and contacts no ENTSO-E;
- menu: `data_sources` and `add_surcharge` only with one source, source priority
  between them and the surcharge entries with several;
- reorder: the dropdown labels and position range, the combined current price's
  `data_source` switches from ENTSO-E to SMARD with different prices, and the
  reload makes no new request.

`tests/test_config_flow.py`: the two menu tests expect the new entry.
`tests/test_translations.py`: all new options strings exist in both languages.

TDD: slice 1 (remove SMARD) was red first, then green with the flow steps and
the cleanup; the later slices were added one by one. Mutation checks: without
`async_schedule_reload` five tests fail; without the setup cleanup the two
removal tests fail. The no-refetch assertion first failed (4 vs 2 calls) and
led to the `_settings_changed` change.

## Commands and results

- Baseline `python -m pytest -q`: 389 passed (T-08 report).
- `python -m pytest -q`: 399 passed.
- `python -m ruff check .`: all checks passed.
- `python -m ruff format . --check`: all files already formatted.

## Deviations and open points

- Added a confirmation step for removing sources and hid `Source priority`
  with a single source; neither is in the acceptance criteria.
- An added source ranks last rather than at its default rank; the operator
  reorders under `Source priority`.
- The setup README paragraph still says entities follow the first source "until
  the per-source entities arrive" (stale since T-08); left for T-11.
- No `strings.json` exists; only `translations/en.json` and `de.json` changed.
- T-10 note: `data.py` is unchanged; the only shared code touched is
  `async_unload_entry` in `__init__.py`.
