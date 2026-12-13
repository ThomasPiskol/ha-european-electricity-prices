# Rename to European Electricity Prices: tickets

Status: **Approved as a whole set on 2026-12-13.**
Epic ID: `rename-european-electricity-prices`.
Integration branch: `epic/rename-european-electricity-prices`, starting commit
`8dba42d`. Approved stories and supporting artifacts: `60d647c`.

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
| T-01 | `99aa7c2` | `pytest -q` 155 passed; `ruff check` and `ruff format --check` clean; leftover-name check on owned paths shows only the manifest repository URLs owned by T-03. Tests later reworked by the maintainer in `386cf12` and restored to literal strings in `723aee4` (157 tests). [Report](reports/T-01.md) |
| T-02 | `128aae7` | Pillow: RGBA PNGs, 256×256 and 512×512, transparent corners, no fringe; `pytest -q` 155 passed; `ruff check` and `ruff format --check` clean. Maintainer selected proposal C. [Report](reports/T-02.md) |
| T-03 | `18bed3f` | `gh repo view`: renamed, PRIVATE; `git fetch` succeeds from the new origin; leftover-name check prints nothing; `pytest -q` 155 passed; `ruff check` and `ruff format --check` clean. [Report](reports/T-03.md) |
| Sensor fix | `063c4d0` | Not a planned ticket: drops the invalid `monetary` device class; new class-validation test; 156 tests. Approved by the maintainer. |
| T-04 | `20574fc` | No old-domain state, directory or log warning; live setup with the real token created the entry, and current price, price horizon and `get_prices` (96 intervals) returned data. [Report](reports/T-04.md) |
| T-05 | `9e9c565` | Code and tests verified at `9e9c565` (157 tests; ruff clean; leftover-name check prints nothing); later commits change documents only. Demo browser step for the icon in the UI awaiting operator verification; the card rendering was confirmed from the maintainer's screenshots. Ticket stays `claimed`. [Report](reports/T-05.md), [code review](code-review.md), [demo](demo.md) |

## Approval record

- 2026-12-13: stories approved as a whole set (`60d647c`).
- 2026-12-13: ticket and verification plan (this file and T-01 to T-05)
  approved as a whole set; implementation not yet authorized to start.
- 2026-12-13: the maintainer asked for `063c4d0` (drop the `monetary` device
  class from the price sensors, which Home Assistant rejects together with
  state class `measurement`). It changes a sensor attribute although the
  stories rule out behavior changes; accepted as a defect fix outside the
  ticket plan.
- 2026-12-13: the maintainer decided that the config entry is titled
  `European Electricity Prices` (US-01.1), fixed in `9e9c565`.
- 2026-12-13: the unpushed T-02 commit message was reworded from `🎨 feat` to
  `✨ feat` to match the documented gitmoji mapping; the rebase renamed the
  commits after it, and the SHAs in this plan and the reports were updated.
- 2026-12-13: the starting commit in this plan and the stories was corrected
  from `8dba42d5` (does not resolve) to `8dba42d`.
