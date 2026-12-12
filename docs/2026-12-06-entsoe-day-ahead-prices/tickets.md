# ENTSO-E day-ahead price tickets

Status: **Original plan approved on 2026-12-06; the workflow/path revision (`docs/` layout, ADR in `docs/adr/`, one file per ticket in `tickets/`) was directed by the operator on 2026-12-06 without changing scope, IDs or dependencies; the post-migration review revision was approved as a whole on 2026-12-06 (see the approval record).**
Epic ID: `entsoe-day-ahead-prices`.
Approved stories and supporting artifacts:
`c8ea60c519f4c03d6481a8efd7ce2f1c76641d1d`.
Original template baseline: `09b4d8699e137bb12cb41d68255a7429a7f47d09`.
The layout migration was committed as `8e6fe2e`.

This plan derives from [US-01 through US-07](user-stories.md),
[research](research.md), [repository assessment](repository-assessment.md) and
the [cached-validity decision](../adr/0001-separate-price-validity-from-refresh-health.md).
The operator authorized implementation on 2026-12-06 after approval of both
the story set and this complete ticket/verification plan.

## Dependency graph

```mermaid
flowchart TB
    T01["T-01 Verification environment"]
    T02["T-02 ENTSO-E price client"]
    T03["T-03 First configured price"]
    T04["T-04 Offline-first refresh lifecycle"]
    T05["T-05 Price statistics and availability"]
    T06["T-06 Schedule response action"]
    T07["T-07 Distribution packaging"]
    T08["T-08 Operator documentation"]
    T09["T-09 Epic review and demo"]
    T01 --> T02
    T02 --> T03
    T03 --> T04
    T04 --> T05
    T04 --> T06
    T03 --> T07
    T05 --> T08
    T06 --> T08
    T07 --> T08
    T08 --> T09
```

## Integration and execution rules

- The [repository agent policy](../../AGENTS.md) applies: **only the main agent
  may write files or perform mutating commands**. Subagents are limited to
  read-only research/exploration/review and return findings as messages.
  This explicit operator constraint overrides implementation-agent dispatch.
- Use the existing integration checkout sequentially. Do not create, use,
  inspect, or clean up Git worktrees or create per-ticket branches.
- Do not invoke the installed `implement-spec` skill; its worktree-based
  execution model conflicts with this approved workflow.
- Integration branch: `epic/entsoe-day-ahead-prices`.
- **Actual integration starting commit:**
  `5bf504a`, the committed plan and main-agent-only execution policy from which
  the integration branch was created. Do not substitute the earlier story
  commit for this baseline.
- Current stage: T-01 through T-09 complete; the epic was merged to `main` as
  pull request #21 on 2026-12-12 with CI passing.
  All code and mutating verification remain main-agent-only.
- Implement one ready ticket at a time directly on the existing integration
  branch. Keep each ticket's changes independently reviewable and commit them
  separately; do not switch branches or use worktrees.
- Verify each ticket on the integration branch with its relevant checks before
  marking it complete or starting a dependent ticket. On failure, repair it
  before proceeding.
- The main agent writes and commits each report at
  `docs/2026-12-06-entsoe-day-ahead-prices/reports/T-XX.md` on the integration
  branch, including criteria evidence, exact checks/results, limitations and
  revision tested. Every commit includes the required coauthor trailer.
- Commit format: `<gitmoji> <type>(<scope>): <subject>`. The main agent drafts
  the Conventional Commits part with the `commit-message-storyteller` skill,
  prefixes the gitmoji for its type (`feat` ✨, `fix` 🐛, `docs` 📝,
  `build` 📦️, `ci` 👷, `test` ✅, `refactor` ♻️, `chore` 🔧), then stages and
  commits each ticket with its report. The skill never commits by itself.
  No commit hooks are installed; the `gitmoji-setup` agent is not run during
  this epic. Existing history is not rewritten.
- Record status and integration commit SHA in the status table below; progress
  updates do not need renewed approval. Scope/criteria/dependency changes do:
  pause affected work, revise and approve the complete plan, commit, then resume.
- T-01 and T-02 completed before this execution-policy migration. Their report
  references to ticket branches/worktrees are historical completion evidence,
  not instructions for future tickets.

### Shared-code conflicts versus dependencies

- T-04 and T-07 are independent after T-03: lifecycle/cache modules versus
  distribution metadata/assets/validation. Their bounded read-only research
  can run in parallel when warranted; the main agent performs their writes
  sequentially. Independence does not authorize implementation subagents.
- T-05 and T-06 share constants and English translations and may share setup
  registration. **Serialize their implementation and commits**, preferably
  T-05 then T-06. Neither requires the other's behavior, so there is no
  dependency arrow between them.
- T-03 is a deliberately coherent conversion ticket: domain identity, config
  flow, initial coordinator and a first real price must change together.
  Splitting the rename from its directly dependent call sites would leave
  the installed template inconsistent. Its scope excludes persistence,
  advanced statistics and schedule actions.
- T-02 adds the new price client beside the template client without changing
  existing sample callers. T-03 migrates all remaining callers and removes
  the old sample form. This expand/migrate/contract sequence keeps the
  intermediate template functional without temporary success-shaped stubs.
- Do not dispatch extra agents for tasks that fit direct execution. When a
  separate context is warranted, explicitly restrict it to read-only work and
  response-only findings. The main agent owns all implementation, verification,
  reports and commits.

## Shared definition of done and checks

Every ticket delivers its stated outcome and committed report, then passes
relevant checks **again on the integrated result**.

For code, use the available TDD skill at the approved public client and Home
Assistant flow/entity/action boundaries. One failing observable behavior test,
then minimal implementation, repeated vertically. Do not bulk-write speculative
tests, mock private helpers or use entsoe-py's output as unquestioned expected
values.

Run Python/Home Assistant validation in the existing Linux devcontainer or an
equivalent explicitly prepared Linux environment with Python 3.14 and Home
Assistant 2026.6.4. Preserve minimum versions; T-01 resolves compatible test
dependencies rather than upgrading Home Assistant.

Smallest relevant commands:

```bash
# Substitute the affected test files listed on the ticket.
python -m pytest -q tests/test_price_client.py
python -m ruff check .
python -m ruff format . --check
```

Commands are Bash because the existing runtime environment is Debian.
Use Windows paths in native PowerShell when managing the repository.
Ticket reports record actual commands and checkout context, not assumed aliases.

Run combined pytest selectors once when a change touches several boundaries.
Escalate to the whole integration suite only for cross-cutting changes,
baseline investigation or final verification.

For documentation/research/configuration-only tickets, perform the stated
non-test verification; add/run no artificial tests for that work. Final
whole-epic checks remain an integration gate, not tests of prose or constants.

Baseline CI is not green: checkout failed before Ruff/hassfest could run;
HACS rejected the private repository. T-01 verifies the checkout fix and local
environment. HACS validation/public installation remains explicitly awaiting
an owner-controlled public repository if still private. Never change visibility
or claim a skipped validation passed.

## Shared vocabulary

Entities (T-04) and the schedule action (T-06) use the same values:

- Refresh status: `ok` (latest refresh succeeded for every requested
  delivery day), `pending` (no refresh attempt has finished since setup,
  including after cache restoration) or `error` (any requested day failed).
- Error category, or null when there is no current failure:
  `authentication`, `rate_limit`, `communication`, `server`, `invalid_data`,
  `ambiguous_data`, `request_rejected`, `storage`.
- Last successful refresh: the time of the latest refresh in which every
  requested day returned `complete`, `partial` or `no_data`. Cache restoration
  and partially successful refreshes never advance it.

## Tickets

Each ticket is a separate file with its stories, prerequisites, acceptance
criteria and evidence. Status and verified commits are recorded in the
integration record below.

- [T-01 - Establish a reproducible verification environment](tickets/T-01-verification-environment.md)
- [T-02 - Add an asynchronous ENTSO-E price client](tickets/T-02-price-client.md)
- [T-03 - Configure the real integration and show its first price](tickets/T-03-first-configured-price.md)
- [T-04 - Make refresh and storage offline-first](tickets/T-04-offline-first-refresh-lifecycle.md)
- [T-05 - Add next price, daily statistics and tomorrow availability](tickets/T-05-price-statistics-availability.md)
- [T-06 - Expose cached schedules through a response action](tickets/T-06-schedule-response-action.md)
- [T-07 - Prepare distributable packaging](tickets/T-07-distribution-packaging.md)
- [T-08 - Write operator installation and usage documentation](tickets/T-08-operator-documentation.md)
- [T-09 - Complete whole-epic review and repeatable demo](tickets/T-09-epic-review-demo.md)

## Status and integration record

| Ticket | Status | Historical execution record | Verified integration commit/merge SHA |
| --- | --- | --- | --- |
| T-01 | Complete; merged-result local checks passed | Historical isolated execution; report retained | `1427031906004c5c1cb77eb01032202c913f204f` |
| T-02 | Complete; 62 client tests and merged-result local checks passed | Historical isolated execution; report retained | `c83c34d2d556dfa47564f3b08315063be5c9db66` |
| T-03 | Complete; combined local and live shape checks passed | Main-agent-only implementation on existing epic checkout | `2c58e63776c2b5de33243a86d224c5124c33dfa8` |
| T-04 | Complete; 96 tests and local lint/format checks passed | Main-agent-only implementation on existing epic checkout | `440435d040dc3f16ad8cc684e1b22adbd36699ac` |
| T-05 | Complete; 122 tests and local format checks passed | Main-agent-only implementation on existing epic checkout | `7dd803b2895015ef5f006c9ed351ac058e7033a0` |
| T-06 | Complete; 141 tests and local lint/format checks passed | Main-agent-only implementation on existing epic checkout | `0ce46de039812fbfebb3af4efa9442e1d61f01d2` |
| T-07 | Complete; hassfest, JSON/YAML, image and lint checks passed; HACS validation unavailable (private repository) | Main-agent-only implementation on existing epic checkout | `0a334806d7a66814675e72255649ed701b5f2ab4` |
| T-08 | Complete; README examples checked against Home Assistant 2026.6.4; live setup, entities and action checked; no public HACS check | Main-agent-only implementation on existing epic checkout | `70040ee454b3ce49d361141c5d9822cf58777e25` |
| T-09 | Complete: review, fixes, 143 tests, Ruff, hassfest and live demo passed; merged as PR #21 on 2026-12-12 with Ruff, client tests and hassfest passing in CI (HACS skipped while private) | Main-agent-only implementation on existing epic checkout | see report T-09 |

## Notes

- No live token, current-response authentication test or definitive data-rights
  clearance exists yet. Operator-dependent demo steps remain explicit.
- Parser capability includes PT30M but does not claim current DE-LU PT30M
  publication. Auction ambiguity has an agreed conservative error outcome.
- Package/validator compatibility is established in T-01/T-07 rather than
  guessed from current online documentation or solved through a runtime upgrade.
- The old research worker still had an invisible pending shell-save request
  when recovery was authorized. Its recovered report is committed in the
  approved story artifact set; do not dispatch another research worker or
  approve a late duplicate overwrite.
- The operator's main-agent-only write constraint changes execution ownership,
  not ticket scope, acceptance criteria or prerequisites. The dependency graph
  remains unchanged; no implementation subagent may be assigned.
- The live DE-LU response shape (curve type, resolution, omitted positions,
  mixed resolutions) and invalid-token response are unverified. T-03 AC7
  verifies them with the operator's token before T-04 builds on them.
- CI triggers only on `main`, so the epic branch had no CI evidence until
  pull request #21 ran it (passed; see report T-09).

## Approval record

- 2026-12-06: US-01 through US-07 approved as a whole and committed as
  `c8ea60c519f4c03d6481a8efd7ce2f1c76641d1d` before this ticket draft.
- Complete T-01 through T-09 dependency/conflict/verification plan:
  **approved as written on 2026-12-06** after presentation of the whole
  document and its verification/dependency summary. User explicitly requested
  that the plan be committed without starting implementation.
- 2026-12-06: Operator explicitly required that subagents never write files and
  only the main agent perform writes. Applied that execution-policy override
  throughout the plan and in repository instructions.
- 2026-12-06: Operator requested "start with implementation"; begin T-01 on
  the recorded epic integration branch.
- 2026-12-06: Operator directed a layout revision: workflow documents live
  under `docs/`, the ADR moved to `docs/adr/`, and each ticket is its own file
  in `tickets/` (text unchanged apart from heading levels, a status header,
  and T-09 AC2/AC6, which replace worktree/merge cleanup wording with
  sequential integration-branch commits, re-approved in the revision below).
  This file remains the plan index. Reports and historical references to
  earlier paths in `reports/` are retained as written.
- 2026-12-06: Post-migration review (grill-with-docs) revision, approved as a
  whole with the story set: "merged" wording replaced by "integrated" in open
  tickets and the story definition of done; stale migration status corrected;
  commit format and `commit-message-storyteller` use defined; shared refresh
  vocabulary added; T-03 AC7 live response-shape and invalid-token check
  added; T-04 AC3/AC5 clarified (per-day fetch isolation, health entities,
  hourly retry for invalid/ambiguous/rejected data); T-06 AC3 references the
  shared vocabulary; T-09 AC7 authorized CI draft pull request added.
  IDs, prerequisites and the dependency graph are unchanged.
- 2026-12-12: During implementation, [ADR 0002](../adr/0002-select-day-ahead-auction-explicitly.md)
  (explicit SDAC/EXAA selection) and [ADR 0003](../adr/0003-refresh-around-expected-publication-time.md)
  (refresh around the expected publication time) were accepted and implemented
  in T-03 to T-06. They supersede the as-approved wording of US-01 AC1, US-02
  AC8, US-05 AC2 and T-04 AC4. The T-09 review found that the stories and
  tickets were not amended at the time; this note restores traceability only.
  See [code-review.md](code-review.md), finding S-1. The operator confirmed
  these deviations on 2026-12-12. Scope, IDs and the dependency graph are
  unchanged.
