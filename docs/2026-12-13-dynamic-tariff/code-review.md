# Code review: dynamic-tariff epic

Reviewed range: `9430a14e275139a2b47166599d0cf456ea27e7c7...HEAD` (26 commits,
code, tests, example card, translations and README; `docs/` excluded from the
diff). Two independent read-only sub-agents reviewed the range, one for each
axis. The main agent triaged the findings, made the fixes and ran the checks.

Sources:
- **Standards:** [CONTRIBUTING.md](../../CONTRIBUTING.md), [AGENTS.md](../../AGENTS.md),
  [the glossary](../GLOSSARY.md), the [ADRs](../adr/) (especially 0007 and 0008),
  the shared rules and test seams in [tickets.md](tickets.md), and the fixed
  smell baseline of the review skill (judgement calls only).
- **Spec:** [user-stories.md](user-stories.md), [tickets.md](tickets.md), the
  [ticket files](tickets/) and the two ADRs. The ticket reports were treated as
  claims to verify.

## Standards

No hard violation. Ruff is the only documented style rule; translations stay in
step (parity tests); ADR 0007 and ADR 0008 hold; test seams S1 to S5 are used;
no comment is noise.

Judgement calls and their resolution:

| # | Finding | Resolution |
|---|---|---|
| 1 | Glossary clash: `SurchargeKind.FIXED` / `fixed` reuse "fixed" while the glossary defines **Fixed tariff** | Not changed. `fixed` is the stored value of the approved format (T-01) and "Fixed amount" is the label in the stories; renaming is a scope change. Open for the operator if the clash matters |
| 2 | Mysterious names: `s` in `_surcharge_selector`, `_removal`, `_PERCENT_SCALE` | **Fixed:** `s` is `surcharge`, `_removal` is `_removal_indexes`. `_PERCENT_SCALE` kept: it is documented at its use as the shift by two decimal places for both ct and % |
| 3 | Duplicated code: the tariff is computed in `DynamicTariffSensor._tariff`, `breakdown_data` and `today_statistics`; the three `async_step_surcharge_*` wrappers; thin `store_*` / `pop_*` wrappers | Accepted. Each path needs a different shape (a float, a record, `Decimal` statistics); the step wrappers are required by Home Assistant's step naming and the `data.py` wrappers keep the call sites readable |
| 4 | Primitive obsession: `breakdown_data` returns a string-keyed dict; unit literals `EUR/kWh` and `ct/kWh` | Accepted. The dict is the exact JSON shape of the records; units are fixed by ADR 0006 and the card style |
| 5 | Message chains and a private access: `hass.config_entries.options._progress` in `preview.py` | Accepted and documented in the T-06 report: core's own preview commands do the same and no public accessor exists |
| 6 | Speculative generality: `surcharges=()` defaults on sensor constructors; `PriceHorizonSensor` inherits an unused `_tariff` | Accepted. The defaults keep the pre-epic tests and direct construction valid (T-03 AC2); production always passes the surcharges |
| 7 | Shotgun surgery when adding a surcharge kind; chart card names are English | Accepted. A new kind is outside the epic; the generated card keeps the example card's English series names |

## Spec

| # | Finding | Resolution |
|---|---|---|
| a1 | US-01 AC7 / shared "recomputing never contacts ENTSO-E": the reload hand-off covers only schedules this process already verified | **Documented.** The README now says the reload makes no request as long as today's and tomorrow's complete schedules were verified since start; an unverified or missing day is requested as usual. Intended behavior (a restored but unverified cache must still be verified once) |
| a2 | US-03 AC3: surcharge names have no length limit, so very long names could push the current price attributes over the recorder's 16 KB limit | **Open for operator decision.** The size was measured (about 2.4 KB with 20 names of 100 characters; the limit needs names averaging over 700 characters). Capping the name length is a new validation rule in T-01 and T-05, a scope change that needs renewed plan approval |
| a3 | Screenshots are not stored; the v2.3.0 claim was never rendered | **Resolved after the review.** The screenshots are now stored in [screenshots/](screenshots/) and indexed in [demo.md](demo.md) (the browser could not write to the workspace, so a reverse proxy on the forwarded port received them). The operator then set v3.0.0 as the minimum apexcharts-card version, so the v2.3.0 claim no longer exists |
| b | Beyond the spec: the verified-schedule hand-off, `ConfigEntryError` for invalid stored surcharges, `entity_unique_id`, the color cycle, the no-op preview unsubscribe | Accepted. The hand-off is required by T-03 AC3 and T-05 AC7 (reloads must not contact ENTSO-E); the others are small and covered by tests |
| c1 | US-05 AC1: negative columns of any series share the red range color | Accepted and documented (README, T-07 report). `colors.ranges` cannot be limited to one series on v2.3.0 |
| c2 | Y axis sized for the sum of all series | Accepted and documented. The README has an optional axis tweak (it needs v3, which is now the minimum version) |
| c3 | US-03 AC4: independently rounded amounts can differ from the rounded price by a few millionths | Accepted. The criterion says "within the 6-decimal rounding"; the test uses a tolerance of 1e-6 and the README says "within that rounding" |
| c4 | US-04 AC2: an empty value shows no preview and no error; **a preview request without `name` raised `KeyError`** | **Fixed** the `KeyError`: a missing name is now an empty name and gets the `empty_name` field error (new test `test_preview_without_a_name_reports_the_empty_name`, red before the fix). The empty value case is intended: nothing is shown until a value is typed (T-06 report) |
| c5 | A surcharge named like a built-in series ("Dynamic tariff", "Day-ahead price", "Current price") duplicates a legend name in the generated card | Accepted and documented (T-08 limitations) |

Translations (English and German parity), availability rules and the order of
the `surcharges` mapping were checked and found correct.

## Changes made

- `config_flow.py`: a missing `name` is treated as empty; two renames.
- `tests/test_config_flow.py`: one new test.
- `README.md`: the reload sentence in the refresh section.

## Final checks

- `python -m pytest -q`: 260 passed.
- `python -m ruff check .` and `python -m ruff format . --check`: clean.

## Open for the operator

1. Cap the surcharge name length (finding a2)? It would be a scope change:
   new validation in T-01 and the options flow, a limit in the stories, and
   translations.
2. Rename the stored kind `fixed` to avoid the glossary clash (finding 1)?
   Not recommended before the format is in use.
