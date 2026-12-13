# Dynamic tariff tickets

Status: **Approved as a whole on 2026-12-13; implementation in progress.**
Epic ID: `dynamic-tariff`.
Integration branch: `epic/dynamic-tariff`, starting commit
`9430a14e275139a2b47166599d0cf456ea27e7c7`.
Approved stories: [user-stories.md](user-stories.md), committed as `0d0345b`.

This plan derives from [US-01 through US-08](user-stories.md),
[research.md](research.md) and
[ADR 0007](../adr/0007-price-entities-report-the-dynamic-tariff.md).

## Dependency graph

```mermaid
flowchart TB
    T01["T-01 Surcharge calculation"]
    T02["T-02 German translation baseline"]
    T03["T-03 Prices report the dynamic tariff"]
    T04["T-04 Price breakdown records"]
    T05["T-05 Manage surcharges in options"]
    T06["T-06 Live preview"]
    T07["T-07 Stacked example card"]
    T08["T-08 Generated chart card action"]
    T09["T-09 Operator documentation"]
    T10["T-10 Translate entity names"]
    T01 --> T03
    T02 --> T10
    T10 --> T03
    T10 --> T09
    T03 --> T04
    T01 --> T05
    T02 --> T05
    T05 --> T06
    T04 --> T07
    T04 --> T08
    T02 --> T08
    T03 --> T09
    T04 --> T09
    T05 --> T09
    T07 --> T09
    T08 --> T09
```

## Tickets

- [T-01 - Calculate the dynamic tariff from ordered surcharges](tickets/T-01-surcharge-calculation.md)
- [T-02 - Translate the existing integration into German](tickets/T-02-german-translation-baseline.md)
- [T-03 - Report the dynamic tariff on the price sensors](tickets/T-03-prices-report-dynamic-tariff.md)
- [T-04 - Add the price breakdown to price records](tickets/T-04-price-breakdown-records.md)
- [T-05 - Manage surcharges in the options menu](tickets/T-05-manage-surcharges-options.md)
- [T-06 - Preview the dynamic tariff while editing](tickets/T-06-live-preview.md)
- [T-07 - Stack the breakdown in the example card](tickets/T-07-stacked-example-card.md)
- [T-08 - Generate a detailed chart card](tickets/T-08-generated-chart-card.md)
- [T-09 - Document surcharges and the dynamic tariff](tickets/T-09-operator-documentation.md)
- [T-10 - Translate entity names](tickets/T-10-translate-entity-names.md),
  implemented after T-02 and before T-03

The final whole-epic review (`code-review.md`) and demo (`demo.md`) follow the
epic workflow after T-09 and are not tickets.

## Integration and execution rules

- The [repository agent policy](../../AGENTS.md) applies:
  - Only the main agent writes files, runs mutating commands and commits.
  - Subagents are read-only.
  - No Git worktrees and no per-ticket branches.
- Implement one ready ticket at a time on `epic/dynamic-tariff`. A ticket is
  ready when its prerequisites are integrated and verified.
- Commit each ticket together with its report,
  `reports/T-XX.md`. The report records:
  - criteria evidence;
  - exact commands and results;
  - limitations;
  - the revision tested.
- Afterwards, record the verified commit below and update the ticket's
  `Status:` line in a separate tracking commit.
- Commit format: `<gitmoji> <type>(<scope>): <subject>`.
  - Draft the message with the `commit-message-storyteller` skill.
  - Prefix the gitmoji for the type: `feat` ✨, `fix` 🐛, `docs` 📝, `test` ✅,
    `refactor` ♻️, `chore` 🔧.
  - Every commit includes the `Co-authored-by: Copilot` trailer.
- If scope, criteria or dependencies change, pause, revise the whole plan, get
  approval and commit before resuming.

## Shared definition of done and checks

- **Outcome.** The ticket delivers its outcome and every acceptance
  criterion, with evidence in its report.
- **Code tickets.**
  - Follow the TDD skill: one failing behavior test, then the minimal code,
    repeated vertically, only at the agreed seams below.
  - Expected values come from worked examples written by hand, never
    recomputed the way the code computes them.
- **Checks.**
  - Run the affected test files, then `python -m ruff check .` and
    `python -m ruff format . --check`.
  - Run the full `python -m pytest -q` before marking a ticket complete,
    because sensor, service and flow behavior share the calculation.
  - Repeat on the integrated result.
- **Translations.** From T-02 on, every new user-facing string is added to
  both `translations/en.json` and `translations/de.json`. The parity test
  enforces this.
- **Token safety.** No token value or token-bearing URL in code, docs, logs,
  reports or demo output.
- **Non-code tickets.** Documentation-only tickets use the review stated on the
  ticket instead of tests.

## Agreed test seams

| Seam | Catches | Misses |
|---|---|---|
| S1 Calculation module: build surcharges from stored options, validate them, compute a price breakdown for a day-ahead price | Arithmetic, order, sign, absolute option, exactness, validation rules | Home Assistant wiring |
| S2 Entity states and attributes via `hass.states` after setting up a `MockConfigEntry` with given options and cached schedules | Wiring into sensors, rounding of reported values, recorder exclusions, reload behavior | Options UI |
| S3 Options flow via `hass.config_entries.options` | Menu paths, forms per kind, validation errors, stored options, no ENTSO-E call | Frontend rendering |
| S4 Preview websocket subscription via `hass_ws_client` | Preview protocol, values, errors | Whether the frontend renders it (demo) |
| S5 Action calls with `return_response` (`get_prices`, `get_chart_card`) | Response shape, generated YAML structure, errors | Card rendering in a browser (demo) |
| S6 Repository file checks (`tests/test_example_card.py`, translation parity test) | README and example drift, missing translation keys | Wording quality (review) |

## Shared-code conflicts

These pairs touch the same files but neither needs the other's behavior.
Serialize their implementation and commits in ticket order.

- T-03 and T-04: `sensor.py`, `price_stats.py`.
- T-10, T-03 and T-04: `sensor.py`, the translations and the sensor tests.
  T-10 is a prerequisite of T-03, so the order is fixed.
- T-04 and T-08: `services.py`, `services.yaml`.
- T-05 and T-06: `config_flow.py`.
- T-05, T-06 and T-08: `translations/en.json`, `translations/de.json`.
- T-07 and T-09: `README.md` (the embedded card).

## Status and integration record

| Ticket | Status | Verified integration commit |
| --- | --- | --- |
| T-01 | resolved | `7389e82` |
| T-02 | resolved | `e7af207` |
| T-03 | resolved | `1a2dce0` |
| T-04 | resolved | `3788ad7` |
| T-05 | resolved | `eb4fd13` |
| T-06 | resolved | `f5f8af2` |
| T-07 | resolved | `a59e63e` |
| T-08 | resolved | `970757e` |
| T-09 | resolved | `16c3340` |
| T-10 | resolved | `c4eccb9` |

## Notes

- **T-06 has a known risk.** Whether Home Assistant's generic flow preview
  renders for a custom integration is unverified. T-06 starts by checking
  this in the devcontainer frontend. US-04 AC4 defines the fallback.
- **T-07 has a known risk.** With `stacked: true`, the example card's
  header-only current price line could stack with the dynamic tariff line.
  T-07 checks the rendered card.
- **Order of independent tickets.** T-01 and T-02 have no prerequisites. T-02
  can go first, so later tickets add German strings directly.
- **Storage format.** Surcharges are stored in the entry options as a list in
  configured order. T-01 defines the stored format. T-05 writes it.

## Approval record

- 2026-12-13: US-01 through US-08 approved as a whole and committed as
  `0d0345b`.
- 2026-12-13: the operator approved the whole ticket and verification plan
  (`tickets.md`, T-01 to T-09 and test seams S1 to S6) and asked to commit it
  without starting implementation.
- 2026-12-13, revision (approved): T-10 added after the T-02 report
  found hardcoded English entity names. T-10 depends on T-02; T-03 and T-09
  depend on T-10. T-04 gains AC6 and T-09 gains AC7. See
  [ADR 0008](../adr/0008-entity-ids-follow-system-language.md).
- 2026-12-13, revision (operator instruction): the minimum apexcharts-card
  version is v3.0.0, not v2.3.0, now that v3.0.0 is released. Affects the
  README prerequisite and notes (T-07 AC4, US-05 AC3); the example card
  itself is unchanged.
