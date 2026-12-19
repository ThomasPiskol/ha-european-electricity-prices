# T-01 report: Rename to German Electricity Prices

## Changes

- `git mv custom_components/european_electricity_prices custom_components/german_electricity_prices`
  (brand icons moved with it).
- Renamed every `european_electricity_prices`, `European Electricity Prices`,
  `european-electricity-prices` and `EuropeanElectricityPrices` in the manifest
  (domain, name), `const.py` (domain, device name), code, docstrings,
  translations (en/de), `services.yaml`, `hacs.json`, `examples/`, `scripts/`
  (including the `EEP_DEMO_*` variables, now `GEP_DEMO_*`, and the demo directory
  `/tmp/german-electricity-prices-demo`), `config/configuration.yaml`, README
  (including entity IDs, action names, anchors, storage key and logger name) and
  SECURITY.md.
- Entity ID prefixes and the storage key follow the domain, so they are now
  `german_electricity_prices`.
- ADR-0008's example entity ID uses the new prefix. ADR-0004 also names the
  `get_prices` action, so its action name uses the new domain too.
- Neutral names such as `ElectricityPricesDataUpdateCoordinator` are unchanged.
- Kept as is: all `ThomasPiskol/ha-european-electricity-prices` URLs (manifest,
  README, SECURITY.md, `.github/`, `.devcontainer.json`); T-12 changes them.
  "coupled European auction" for SDAC (README, glossary) is a factual market
  description, not the integration name; T-02 removes the auction choice.
- Untouched: epics dated before 2026-12-19, ADR-0005, ADR-0009 and this epic's
  documents. CONTRIBUTING.md and AGENTS.md had no old name.

## Tests

No tests added. Existing tests changed only in the domain and package path
(imports, patch targets, fixtures, entity IDs).

## Commands run

- `python -m pytest -q`: 260 passed.
- `python -m ruff check .`: all checks passed.
- `python -m ruff format . --check`: 184 files already formatted.
- `git grep -niE "european.?electricity.?prices"` outside historical epics,
  ADR-0005, ADR-0009 and this epic: only repository URLs and the
  `.devcontainer.json` name (the repository slug).

## Deviations and open points

- ADR-0004 was edited in addition to ADR-0008 (action name only).
- `GEP_DEMO_*` env var rename is not required by the task but follows the old
  `EEP_` abbreviation.
- Existing dev config entries under the old domain are not migrated (ADR-0009).
