# T-07 report: Choose data sources at setup

## Changes

- **Config flow** (`config_flow.py`):
  - `user` step: one multi-select field `data_sources` (ENTSO-E, SMARD,
    Energy-Charts; list mode, all preselected). Selecting none shows the field
    error `no_data_source`. The selection is turned into the source priority:
    the selected sources in the default order ENTSO-E > SMARD > Energy-Charts,
    whatever order they were submitted in.
  - `token` step (new, the former token form of `user`): only shown when ENTSO-E
    is selected; validates with the unchanged live request and the existing
    error mapping (`auth`, `connection`, `rate_limit`, `invalid_data`,
    `unknown`), and hands the fetched schedules to setup as before. Without
    ENTSO-E the entry is created at once, with no request and no token.
  - One entry per instance: the unique ID (`DE_LU.eic`) is claimed at the start
    of the `user` step, so a second flow aborts with `already_configured` before
    asking anything (previously it aborted only after the token was validated).
  - Reauth (`async_step_reauth`) aborts with `reauth_not_applicable` for an
    entry that does not use ENTSO-E; otherwise `reauth_confirm` is unchanged and
    keeps the stored sources.
- **Setup** (`__init__.py`): `_price_sources` creates a client only for each
  stored source, in stored priority order: `EntsoePriceClient(token, session)`,
  `SmardPriceClient(session)`, `EnergyChartsPriceClient(session)`, all with the
  shared aiohttp session. `runtime_data.coordinators` follows that order;
  entities still use `coordinators[0]` until T-08.
  - Stored sources with no usable value raise `ConfigEntryError`; ENTSO-E listed
    without a token raises `ConfigEntryAuthFailed` (reauth).
- **Source independence at setup** (decision, see below):
  `_async_settle_failed_first_refreshes`, with
  `ElectricityPricesDataUpdateCoordinator.retry_after_failed_setup()`.
- `data.py`: `entry_source_priority(entry)`; `const.py`: `CONF_DATA_SOURCES`
  (form field), `CONF_SOURCE_PRIORITY` (stored).
- **Translations** (`en.json`, `de.json`): `config.step.user` (description,
  `data_sources` label and description), new `config.step.token`,
  `config.error.no_data_source`, `config.abort.reauth_not_applicable`,
  `selector.data_source.options.*`.
- **Docs**: README (Setup, reauth, failed-first-request behavior), CONTRIBUTING
  (`sources` fixture, token step), GLOSSARY (source priority).

## Stored config data shape (for T-08/T-09)

`entry.data`:

```json
{ "source_priority": ["entsoe", "smard", "energy_charts"], "security_token": "..." }
```

- `source_priority` is the ordered list of *selected* sources (values of
  `DataSource`), most preferred first. The selection and the priority are one
  list: a source is selected exactly when it is in the list. The list is in
  `entry.data`, not in `entry.options`; T-09 must decide whether to move it.
- `security_token` is present only when ENTSO-E is selected.
- `entry_source_priority(entry)` is the reader. A missing `source_priority`
  (entry created before this task) returns `(ENTSOE,)`; unknown and repeated
  values are dropped; a non-list yields `()`, which setup rejects.
- `entry.options` is unchanged (surcharges only). The flow handler's `VERSION`
  stays 1, since no release exists.
- The coordinators are in `entry.runtime_data.coordinators` in that order.

## Decision: a failing source at setup

The shared acceptance requirement "A failure in one source never affects another
source's entities" rules out failing the whole entry because one of several
sources fails its first refresh. So:

- Setup runs every coordinator's first refresh (in sequence, in priority order),
  and collects each `ConfigEntryNotReady` / `ConfigEntryAuthFailed`.
- All sources failed: setup raises the first failure, preferring an
  authentication failure (so reauth starts). With one source this is exactly the
  old behavior.
- At least one source worked: the entry loads. Each failed coordinator is told to
  `retry_after_failed_setup()`, which schedules the retry the coordinator
  planned when it failed but withheld because setup was going to be abandoned.
  A rejected ENTSO-E token starts reauth (`entry.async_start_reauth`) while the
  other sources keep running; that coordinator stops refreshing, as after a
  later authentication failure.
- I tried `asyncio.gather` for the first refreshes. It broke
  `test_setup_without_coverage_retries_and_honors_rate_limit` (the retried setup
  was still running when the test's `advance` returned, Home Assistant does not
  track those child tasks), so the refreshes stay sequential. ENTSO-E's slow
  validation request is made in the config flow, and the first refresh then
  adopts its result, so the extra setup time is small.

## Tests

Seams: the config flow through `hass.config_entries.flow` and entry setup through
`hass.config_entries` with scripted sources. The new `sources` fixture
(`conftest.py`) patches the request boundary of all three real clients with one
`FakeUpstream` each; `upstream` is now `sources[ENTSOE]`.

- `tests/test_config_flow.py`:
  - sources step: fields and defaults (all three, in order, multiple);
  - only SMARD: no token step, no request, stored data `{"source_priority":
    ["smard"]}`;
  - all three: token step, validation call, stored data with token and priority;
  - submitted order does not matter; invalid token for each of the five errors
    keeps the token step open; no source selected shows `no_data_source`; second
    entry aborts at once;
  - reauth: replaces the token and keeps the sources; entry without ENTSO-E
    aborts `reauth_not_applicable`;
  - existing token-form tests now go through the sources step (user) or an
    ENTSO-E entry (reauth).
- `tests/test_source_selection.py` (new): SMARD + Energy-Charts set up without a
  token (no ENTSO-E request, SMARD attribution on the entity); stored order ranks
  the coordinators; an entry without stored sources runs ENTSO-E only; three
  unusable stored values fail setup without a request; ENTSO-E without a token
  asks for reauth; a failing source does not stop the others and recovers alone
  (mutation-checked: dropping `retry_after_failed_setup()` fails it); all sources
  failing is `SETUP_RETRY`; a rejected token starts reauth while SMARD runs, and
  alone is `SETUP_ERROR` with reauth.
- `tests/test_translations.py`: every new setup string exists in both languages
  (the existing parity tests cover equal keys and placeholders).

TDD: slices 1 (sources step, only SMARD) and the reauth guard were seen red
first (ImportError on the new constants, then the missing abort). The token
step, priority, no-source and invalid-token tests came with the same change as
slice 1's implementation (the step split was one design) and were green on
first run; the setup tests were red before the setup change (5 failures),
except the three unusable-stored-value cases, which failed setup earlier for the
wrong reason (a `KeyError` on the missing token) and so stayed green.

## Commands and results

- Baseline `python -m pytest -q`: 349 passed.
- `python -m pytest -q`: 374 passed.
- `python -m ruff check .`: all checks passed.
- `python -m ruff format . --check`: 199 files already formatted.

## Deviations and open points

- Until T-08, entities follow `coordinators[0]`. If the highest-priority source
  failed its first refresh but a lower one works, the entities are unavailable
  until the first one recovers, although the entry is loaded. T-08 removes this.
- Authentication failure of ENTSO-E at setup with other sources working starts
  reauth, and ENTSO-E stays stopped until the token is replaced; this follows the
  coordinator's existing rule for later authentication failures.
- The ENTSO-E validation request in the config flow still fetches only ENTSO-E
  prices; SMARD and Energy-Charts are not probed at setup (they need no
  credentials and their first refresh runs in setup).
- The attribution texts and the ENTSO-E "Source:" wording are unchanged (T-08).
- The `user` step's description lists the default ranking in text; reordering is
  T-09.
