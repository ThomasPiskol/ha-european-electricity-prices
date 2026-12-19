# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.
All workflow documents live under `docs/`. The glossary (`docs/GLOSSARY.md` instead of a root
`GLOSSARY.md`) and these configuration files differ from the skill defaults.

## Before exploring, read these

- **`docs/GLOSSARY.md`**: the shared glossary (single-context repo; there is no `GLOSSARY-MAP.md`).
- **`docs/adr/`**: ADRs that touch the area you're about to work in.

If any of these files don't exist, **proceed silently**. Don't flag their absence; don't suggest creating them upfront. The `/domain-modeling` skill creates them lazily when terms or decisions actually get resolved.

## File structure

```
/
├── AGENTS.md
├── docs/
│   ├── GLOSSARY.md
│   ├── adr/                                  ← all ADRs
│   ├── agents/                               ← these configuration files
│   └── 2026-12-06-entsoe-day-ahead-prices/   ← epic
│       ├── user-stories.md
│       ├── tasks.md                          ← plan index
│       ├── tasks/                            ← one file per task
│       ├── reports/
│       ├── <feature-slug>/                   ← optional feature: user-stories.md, tasks/
│       └── ...
├── custom_components/
└── tests/
```

Pass these paths to skills explicitly instead of relying on their defaults. Don't duplicate
glossaries or ADRs. Historical reports may mention older paths; leave them as written.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in `docs/GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in the glossary yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `/domain-modeling`).

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts ADR-0007 (event-sourced orders), but worth reopening because…_

## Workflow constraints

For epic work, use the existing checkout and integration branch sequentially. Never create, use,
inspect, or clean up Git worktrees, and never create per-task branches. Do not invoke
`implement-spec` or another skill that needs a worktree or per-task-branch workflow.
