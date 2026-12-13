# Rename to European Electricity Prices: tickets

Status: **Approved as a whole set on 2026-12-13.**
Epic ID: `rename-european-electricity-prices`.
Integration branch: `epic/rename-european-electricity-prices`, starting commit
`8dba42d5`. Approved stories and supporting artifacts: `60d647c`.

This plan derives from [US-01 through US-04](user-stories.md) and
[ADR 0005](../adr/0005-rename-to-european-electricity-prices.md).

## Dependency graph

```mermaid
flowchart TB
    T01["T-01 Rename domain and code identity"]
    T02["T-02 Brand icon"]
    T03["T-03 Repository and documentation"]
    T04["T-04 Clean development instance"]
    T05["T-05 Epic review and demo"]
    T01 --> T02
    T01 --> T03
    T01 --> T04
    T02 --> T05
    T03 --> T05
    T04 --> T05
```

## Tickets

| ID | Ticket | Stories | Prerequisites |
| --- | --- | --- | --- |
| T-01 | [Rename domain and code identity](tickets/T-01-rename-domain-and-code-identity.md) | US-01, US-03 (3, 4) | none |
| T-02 | [Brand icon](tickets/T-02-brand-icon.md) | US-02 | T-01 |
| T-03 | [Repository and documentation](tickets/T-03-repository-and-documentation.md) | US-03 (1, 2) | T-01 |
| T-04 | [Clean development instance](tickets/T-04-clean-development-instance.md) | US-04 | T-01 |
| T-05 | [Epic review and demo](tickets/T-05-epic-review-and-demo.md) | all | T-02, T-03, T-04 |

## Integration and execution rules

- The [repository agent policy](../../AGENTS.md) applies: only the main agent
  writes files and runs mutating commands; subagents are read-only.
- Work sequentially on the integration branch in the existing checkout. No
  worktrees, no per-ticket branches, no `implement-spec`.
- Move files with `git mv` so history follows the rename.
- Never print, log or write the `ENTSO-E` security token or a token-bearing URL.

## Leftover-name check

Used by T-01, T-03 and T-05. It must print nothing once T-03 is integrated
(T-01 runs it restricted to the paths it owns):

```sh
git grep -nIE 'grid_price|grid-price|Grid Price|GridPrice|GP_DEMO' -- . \
  ':!docs/2026-12-06-*' ':!docs/2026-12-12-*' \
  ':!docs/2026-12-13-rename-european-electricity-prices/*' \
  ':!docs/adr/0005-*'
```

This epic's own planning documents are excluded because they necessarily name
the old identity. The glossary needs no exclusion: its _Avoid_ entries use
"grid price", which the case-sensitive patterns do not match.

## Shared definition of done

- Acceptance criteria met, with the evidence named in the ticket.
- `python -m ruff check .`, `python -m ruff format . --check` and
  `python -m pytest -q` pass on the integration branch.
- Ticket committed with its report in [reports/](reports/); the verified commit
  is recorded below, and the ticket's `Status:` updated in a later tracking
  commit.

## Shared-code conflicts

- T-01 and T-03 both edit `manifest.json`: T-01 owns `domain` and `name`, T-03
  owns `documentation` and `issue_tracker`. T-03 starts after T-01.
- T-01 leaves the README to T-03, so the README shows the old entity IDs
  between those two tickets.

## Integration record

| Ticket | Verified commit | Checks |
| --- | --- | --- |
| T-01 | `99aa7c2` | `pytest -q` 155 passed; `ruff check` and `ruff format --check` clean; leftover-name check on owned paths shows only the manifest repository URLs owned by T-03. [Report](reports/T-01.md) |
| T-02 | `647275c` | Pillow: RGBA PNGs, 256×256 and 512×512, transparent corners, no fringe; `pytest -q` 155 passed; `ruff check` and `ruff format --check` clean. Maintainer selected proposal C. [Report](reports/T-02.md) |
| T-03 | `e554f3d` | `gh repo view`: renamed, PRIVATE; `git fetch` succeeds from the new origin; leftover-name check prints nothing; `pytest -q` 155 passed; `ruff check` and `ruff format --check` clean. [Report](reports/T-03.md) |
| T-04 | `475f5f9` | Criteria 1 and 2 verified (no old-domain state or directory; fresh log has no `grid_price` warning). Criterion 3 awaiting operator verification: ENTSO-E unreachable from the container and the dev instance is not onboarded. [Report](reports/T-04.md) |

## Approval record

- 2026-12-13: stories approved as a whole set (`60d647c`).
- 2026-12-13: ticket and verification plan (this file and T-01 to T-05)
  approved as a whole set; implementation not yet authorized to start.
