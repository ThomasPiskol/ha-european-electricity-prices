# German multi-source prices tasks

Status: **Approved as a whole on 2026-12-19; implemented; final review, demo and changelog complete.**

```mermaid
flowchart TB
  T01["T-01: Rename to German Electricity Prices"] --> T02["T-02: Remove the auction choice"]
  T02 --> T03["T-03: Source-neutral refresh per data source"]
  T03 --> T04["T-04: SMARD data source"]
  T03 --> T05["T-05: Energy-Charts data source"]
  T03 --> T06["T-06: Combined price schedule"]
  T04 --> T07["T-07: Choose data sources at setup"]
  T05 --> T07
  T06 --> T08["T-08: Per-source and combined entities"]
  T07 --> T08
  T08 --> T09["T-09: Change data sources in options"]
  T08 --> T10["T-10: Services, chart card and preview"]
  T09 --> T11["T-11: Document and live-check data sources"]
  T10 --> T11
  T11 --> T12["T-12: Rename the GitHub repository"]

  classDef done fill:#2da44e,stroke:#116329,color:#ffffff,stroke-width:1px
  classDef inflight fill:#f5b942,stroke:#7d4e00,color:#000000,stroke-width:4px
  classDef todo fill:#cf222e,stroke:#82071e,color:#ffffff,stroke-width:2px,stroke-dasharray:6 4
  class T01 done
  class T02 done
  class T03,T04,T05,T06,T07,T08,T09,T10,T11,T12 done
```

🟢 done · 🔶 in flight · 🟥 not done

| Task | Prerequisites | Merge commit |
|---|---|---|
| 🟢 [T-01: Rename to German Electricity Prices](tasks/T-01-rename-german-electricity-prices.md) | none | `e31d3b2` |
| 🟢 [T-02: Remove the auction choice](tasks/T-02-remove-auction-choice.md) | T-01 | `1236727` |
| 🟢 [T-03: Source-neutral refresh per data source](tasks/T-03-source-neutral-refresh.md) | T-02 | `9836844` |
| 🟢 [T-04: SMARD data source](tasks/T-04-smard-data-source.md) | T-03 | `a9aad62` |
| 🟢 [T-05: Energy-Charts data source](tasks/T-05-energy-charts-data-source.md) | T-03 | `19ab26b` |
| 🟢 [T-06: Combined price schedule](tasks/T-06-combined-price-schedule.md) | T-03 | `78063d1` |
| 🟢 [T-07: Choose data sources at setup](tasks/T-07-choose-data-sources-at-setup.md) | T-04, T-05 | `9437c6c` |
| 🟢 [T-08: Per-source and combined entities](tasks/T-08-per-source-and-combined-entities.md) | T-06, T-07 | `149195f` |
| 🟢 [T-09: Change data sources in options](tasks/T-09-change-data-sources-in-options.md) | T-08 | `d26427a` |
| 🟢 [T-10: Services, chart card and preview](tasks/T-10-services-chart-card-preview.md) | T-08 | `f807f1c` |
| 🟢 [T-11: Document and live-check data sources](tasks/T-11-document-and-live-check.md) | T-09, T-10 | `b3cfafc` |
| 🟢 [T-12: Rename the GitHub repository](tasks/T-12-rename-github-repository.md) | T-11 | `110138b` |

## Epic

- Epic directory: `docs/2026-12-19-german-multi-source-prices/`
- Epic branch: `epic/german-multi-source-prices`
- Starting commit: `b4cae37ca334de25ff6df4d9567fe80aa4ce3917` (`main`)
- Approved stories: [user-stories.md](user-stories.md), committed as `801ca88`

## Shared rules

- The [user stories' shared acceptance requirements](user-stories.md#shared-acceptance-requirements)
  apply to every task: the combination rule, independent sources, prices,
  attribution, translations, token safety and test evidence.
- Use the [glossary](../GLOSSARY.md) terms in code, tests and docs, and follow
  ADR-0001, ADR-0003, ADR-0004, ADR-0006 to ADR-0011.
- Code tasks follow the TDD skill: one vertical red-to-green slice at a time,
  tested only at the seams listed in the task. Expected values come from
  recorded responses or worked examples, never recomputed the way the code does.
- HTTP is tested with the `aioclient_mock` fixture and recorded responses
  stored under `tests/fixtures/`. No test contacts a real API.
- Task implementers follow [AGENTS.md](../../AGENTS.md): they work only in their
  own worktree and task branch, and never print or write
  `ENTSOE_SECURITY_TOKEN`.

## Shared definition of done

1. Every acceptance criterion of the task is met, with the listed evidence.
2. On the task branch: `python -m pytest -q`, `python -m ruff check .` and
   `python -m ruff format . --check` pass.
3. The report `reports/<ID>-<slug>.md` lists the changes, the tests added, the
   commands run with their results, and any deviation or open point.
4. The work and the report are committed on the task branch.
5. The coordinator has merged the branch into the epic branch, and the checks
   in step 2 pass on the merged result.

## Shared-code conflicts

These pairs have no dependency but edit the same files, so they are not run at
the same time:

- **T-09 and T-10:** `strings.json` and `translations/*.json`, and the runtime
  data in `data.py`.

T-04, T-05 and T-06 run in parallel. Each adds its own module and tests. If
`const.py` needs new constants in more than one of them, the coordinator
resolves the merge.

## Notes

- From T-03 until T-08, the existing entities are bound to the highest-priority
  source's coordinator. T-08 replaces this with the per-source and combined
  entities.
- T-12 changes the public repository and is done by the coordinator after the
  operator confirms it at dispatch.

## Approval record

- 2026-12-19: user stories approved as a whole set (`801ca88`).
- 2026-12-19: task and verification plan approved as a whole (this commit).
