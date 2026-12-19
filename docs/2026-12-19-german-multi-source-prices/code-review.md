# Code review: German multi-source prices

Reviewed `b4cae37...1800503` (all 12 tasks, 119 files) on two axes with
read-only reviewers. Standards sources: `AGENTS.md`, `CONTRIBUTING.md`,
`docs/GLOSSARY.md`, ADRs, the epic's shared rules and the smell baseline. Spec
sources: the approved user stories, `tasks.md`, the task files and ADRs.

Fixes were made on a branch and merged as `fa9efc6`
([report](reports/review-fixes.md)). The merged result passes `pytest` (418),
`ruff check` and `ruff format --check`.

## Standards

No hard violations of tooling or documented standards beyond two documentation
slips. No secrets or token-like strings, no stale "European" naming outside
historical documents, and tests use literal expected values.

| Finding | Resolution |
|---|---|
| `services.py` docstring said the chart card "never contacts ENTSO-E" | **Fixed**: "a data source". |
| `CONTRIBUTING.md` described only ENTSO-E localhost client fixtures | **Fixed**: now covers `aioclient_mock` for SMARD and Energy-Charts. |
| Duplicated Code across the three clients (response-size guard, EUR/MWh to EUR/kWh shift, day bounds, complete/partial/no-data derivation, Retry-After parsing) and in the config flow (token form, source selector) | **Deferred, judgement call.** Each client is small and independent; a shared helper module is a possible follow-up refactor, not required by the stories. |
| Repeated Switches on `DataSource` (`_price_sources`, display names, ENTSO-E special cases) | **Deferred, judgement call.** Three fixed sources are out of scope to extend; revisit if a source is added. |
| Speculative Generality: `ElectricityPricesData.coordinator` is used only by tests | **Deferred.** Small convenience accessor; remove if it stays unused. |
| Refused Bequest / Feature Envy in source-specific entities using `_coordinators[0]` | **Deferred, judgement call.** |
| Primitive Obsession in options-flow form keys; `scripts/live-check` repeats zone constants and builds the raw ENTSO-E request | **Accepted.** The raw check is intentional (it inspects the response shape the client hides). |

## Spec

Requirements checked against the code: combination per instant by priority
(including cached intervals and mixed resolutions), source independence,
refresh health separate from price validity, reauth only for ENTSO-E, one entry
per instance, attribution wording, English and German translation parity,
token and cache deletion on source removal, no orphaned entity IDs, and the
live-check report.

| Finding | Resolution |
|---|---|
| SMARD HTTP 429 and Retry-After were not honored (shared requirement: Retry-After for each source) | **Fixed** test-first: SMARD raises the rate-limit error with Retry-After. README updated. |
| Dead legacy code (auction-key cache discard, legacy per-entry cache store) although migration is out of scope | **Fixed**: removed after confirming it was unreachable. |
| `get_prices` drops the top-level `refresh_status`, `last_successful_refresh` and `error_category` | **Not a defect.** T-10 criterion 1 approved replacing them with per-source health; nothing is released, and ADR-0004 documents it. |
| Unrequested behavior: confirmation step before removing a source, hiding **Source priority** with one source, added sources rank last, no `state_class` on per-source prices, `auction` attribute removed, Energy-Charts 404 and SMARD newest-week mapped to no data | **Accepted.** All are documented in task reports and the README. The last two were found by the live check. |
| A fetched no-data schedule replaces cached known intervals for that day (inherited behaviour) | **Accepted, low risk.** A source that had data for a day and later reports none is not expected. |
| Missing ENTSO-E token on a loaded entry aborts the whole entry | **Accepted.** Only a corrupt entry can reach it. |

## Summary

Standards: 7 findings (2 fixed, 4 deferred, 1 accepted); worst: duplicated
client helpers across the three source clients (deferred). Spec: 6 findings
(2 fixed, 4 accepted or not a defect); worst: the missing SMARD Retry-After
handling (fixed).
