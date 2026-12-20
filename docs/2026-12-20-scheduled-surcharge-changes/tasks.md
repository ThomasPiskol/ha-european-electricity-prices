# Scheduled surcharge changes: task plan

```mermaid
flowchart TB
  T01["T-01: Apply scheduled values per price interval"] --> T02["T-02: Surcharge list form"]
  T02 --> T03["T-03: Kind-change rule and scheduled-value errors"]
  T03 --> T04["T-04: README"]

  classDef done fill:#2da44e,stroke:#116329,color:#ffffff,stroke-width:1px
  classDef inflight fill:#f5b942,stroke:#7d4e00,color:#000000,stroke-width:4px
  classDef todo fill:#cf222e,stroke:#82071e,color:#ffffff,stroke-width:2px,stroke-dasharray:6 4
  class T01,T02 done
  class T03 inflight
  class T04 todo
```

🟢 done · 🔶 in flight · 🟥 not done

| Task | Prerequisites | Merge commit |
|---|---|---|
| 🟢 [T-01: Apply scheduled values per price interval](tasks/T-01-apply-scheduled-values.md) | none | `7b7ee35` |
| 🟢 [T-02: Surcharge list form](tasks/T-02-surcharge-list-form.md) | T-01 | `bfcff21` |
| 🔶 [T-03: Kind-change rule and scheduled-value errors](tasks/T-03-kind-change-and-schedule-errors.md) | T-02 | |
| 🟥 [T-04: README](tasks/T-04-readme.md) | T-03 | |

## Epic

- Stories: [user-stories.md](user-stories.md), approved on 2026-12-20.
- Epic branch: `epic/scheduled-surcharge-changes`, starting commit
  `fb05907e29bcab312af77ed5b2f0b150453ec0ba`.
- Design inputs: [mockups](mockups/mockups.md) (variant D, revised),
  [spike.md](spike.md),
  [ADR-0013](../adr/0013-edit-all-surcharges-in-one-list-form.md).

## Shared rules

- Follow the TDD skill at the agreed seams only:
  - the **tariff calculation**: a price interval plus surcharges with
    scheduled values gives the price breakdown;
  - the **entities and service**, through the Home Assistant test harness with
    a frozen clock;
  - the **options flow API**;
  - the **preview websocket command**.
  Expected values come from worked examples, never recomputed the way the code
  does.
- Use the glossary terms **Scheduled value** and **Effective date** in code,
  tests and texts.
- Keep the minimum Home Assistant version at 2026.10.4, and do not bump the
  config-entry version.
- English and German translations for every new or changed text.

## Shared definition of done

- The task's acceptance criteria are met, with the verification evidence
  named in the task.
- `scripts/lint` leaves no changes or findings, and `python -m pytest -q`
  passes in full on the task branch and again on the epic branch after the
  merge.
- A report at `reports/<ID>-<slug>.md` lists what changed, the tests added,
  the commands run with their results, and any deviation or open point. It is
  committed with the work on the task branch.
- Commits follow the repository's gitmoji conventional-commit style, made
  with the `git-commit` skill.

## Shared-code conflicts

All four tasks form one chain, so no tasks run in parallel. Apart from the
dependencies, they also share files:

- T-01 and T-02: `preview.py` (T-01 passes the interval start; T-02 rewrites
  the preview input).
- T-02 and T-03: `config_flow.py`, `preview.py`, `translations/en.json`,
  `translations/de.json` and `tests/test_config_flow.py`.
- T-03 and T-04: the kind-change rule that the README describes.

## Notes

- T-03's kind-change rule identifies a surcharge by its name, ignoring case,
  because list rows have no stable ID; decided on 2026-12-20. A visible ID per
  row was rejected: it would show as an editable field in every row dialog. A
  rename combined with a kind change in one Submit counts as a new surcharge.
  Deleting a surcharge and recreating it under the same name in one Submit
  counts as a kind change, so it is rejected only when the surcharge has
  scheduled values.
- The final review, `demo.md` with screenshots of D1–D6 as built, and the
  changelog entry follow after T-04, as in the epic workflow.

## Approval record

- 2026-12-20: user stories approved as a whole set.
- 2026-12-20: task and verification plan approved as a whole, in sequential
  mode on the epic branch, with kind-change rule (b) and matching by name.
- 2026-12-20: plan re-approved after a completeness check. T-01 gained the
  reload on a schedule-only change. T-02 gained placeholders in error
  messages, an English fallback for other languages, past effective dates,
  `tests/test_options_sources.py` and a manual check of an error message.
  The glossary gained **Base value**.
