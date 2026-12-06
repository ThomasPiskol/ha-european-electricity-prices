# ENTSO-E day-ahead price tickets

Status: **Approved; implementation started on 2026-12-06.**
Epic ID: `entsoe-day-ahead-prices`.
Approved stories and supporting artifacts:
`c8ea60c519f4c03d6481a8efd7ce2f1c76641d1d`.
Original template baseline: `09b4d8699e137bb12cb41d68255a7429a7f47d09`.

This plan derives from [US-01 through US-07](user-stories.md),
[research](research.md), [repository assessment](repository-assessment.md) and
the [cached-validity decision](adr/0001-separate-price-validity-from-refresh-health.md).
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
- Integration branch: `epic/entsoe-day-ahead-prices`.
- **Actual integration starting commit:**
  `5bf504a`, the committed plan and main-agent-only execution policy from which
  the integration branch was created. Record committed status before creating
  ticket worktrees; do not substitute the earlier story commit for this baseline.
- Current stage: T-01 complete; T-02 implemented and awaiting its merge gate.
  All code and mutating verification remain main-agent-only.
- At implementation time, each ready ticket uses its own worktree/branch based
  on the current verified integration head, managed and implemented by the
  main agent. Suggested branch names:
  `ticket/entsoe-day-ahead-prices-t-01`, etc.
- Merge one green ticket at a time. Verify the merged result with its relevant
  checks before marking complete or releasing dependents. On failure, repair
  before any more merges; retain the ticket branch/worktree until green.
- The main agent writes and commits each report at
  `developer/2026-12-06-entsoe-day-ahead-prices/reports/T-XX.md` on its ticket
  branch, including criteria evidence, exact checks/results, limitations and
  revision tested. Commit completed tickets with the available git-commit skill
  when implementing. Every commit includes the required coauthor trailer.
- Before cleanup, verify all useful work/report/fixtures are committed and
  merged. Remove only worktrees and branches created for this workflow;
  never delete unmerged work or unrelated environment artifacts.
- Record status and merge SHA in the status table below; progress updates do
  not need renewed approval. Scope/criteria/dependency changes do: pause affected
  work, revise and approve the complete plan, commit, then resume.

### Shared-code conflicts versus dependencies

- T-04 and T-07 are independent after T-03: lifecycle/cache modules versus
  distribution metadata/assets/validation. Their bounded read-only research
  can run in parallel when warranted; the main agent performs their writes
  and verification. Independence does not authorize implementation subagents.
- T-05 and T-06 share constants and English translations and may share setup
  registration. **Serialize their merges and implementation**, preferably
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
  reports, commits, merges and cleanup.

## Shared definition of done and checks

Every ticket delivers its stated outcome and committed report, then passes
relevant checks **again on the merged integration result**.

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
Use Windows paths in native PowerShell when managing the repository/worktrees.
Ticket reports record actual commands/worktree paths, not assumed local aliases.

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

## T-01 - Establish a reproducible verification environment

**Stories:** shared definition of done; US-06.
**Prerequisites:** none.
**Outcome:** Contributors can install compatible verification tooling and run
the existing checks without the template's known private-checkout blocker.
**Kind:** configuration/tooling; no behavior tests.

### Acceptance criteria

1. Resolve and pin a compatible pytest/custom-component test package and its
   dependencies for HA 2026.6.4/Python 3.14. Preserve the existing runtime
   pin; do not use whichever package version forces an HA upgrade.
2. Update the development dependency manifest, and document setup/check
   commands. Install only after manifest changes or a missing-tool failure.
3. Correct checkout permissions narrowly where required, using `contents: read`
   rather than broad write permissions. Verify actual checkout behavior rather
   than asserting that every "Repository not found" error has that one cause.
4. Gate the HACS action explicitly for public repository availability and
   document the private-repository limitation. No blanket ignored errors,
   false-green validation or visibility change.
5. Keep lint/hassfest paths usable. Add the pytest CI job with the first real
   tests in T-02, so this ticket does not introduce a failing empty-suite job or
   hide "no tests collected" as success.

### Completion evidence

- Dependency installation/resolution and `python -m pip check` succeed in
  the documented Linux runtime.
- Existing Ruff check/format pass. If pre-existing violations block this,
  report them and obtain a scoped plan correction rather than fixing unrelated
  code or marking the ticket green despite a failed required check.
- Workflow YAML and permissions are reviewed; actual CI checkout succeeds
  when an authorized branch push/run is available. If unavailable, record that
  limitation and prove local commands instead; do not publish automatically.
- Reproduce the setup commands from a clean environment; no pytest execution
  is needed for this configuration-only ticket.

**Expected files:** development dependencies, CI workflows and focused
development instructions. No runtime integration changes.

## T-02 - Add an asynchronous ENTSO-E price client

**Stories:** US-02; shared numeric/time/security requirements.
**Prerequisites:** T-01.
**Outcome:** One public client call returns validated native-interval schedules
or explicit categorized errors from ENTSO-E.
**Kind:** code.

### Acceptance criteria

1. Add a typed client/model beside the existing sample API, using the shared
   aiohttp session supplied by callers. A public asynchronous fetch accepts
   the selected zone and aware delivery-day windows and returns per-day
   coverage/publication outcomes.
2. Send A44, matching DE-LU domains, documented A01 contract filtering and
   correctly encoded UTC windows. No unverified fixed classification selector.
3. Decode A01 and A03, multiple periods and supported PT15M/PT30M/PT60M
   resolutions; preserve signed finite amounts and source metadata, converting
   MWh prices to kWh without premature rounding.
4. Distinguish explicit no-matching-data acknowledgment from generic 999
   rejection, invalid document, authentication, rate limit and transport/server
   failure. Inspect XML even for HTTP 200 acknowledgments.
5. Deduplicate identical coverage; reject inconsistent metadata, conflicting
   auction candidates, invalid positions and unsupported document/curve data.
   Missing A01 positions remain incomplete; valid A03 blocks are decoded.
6. Use the planned 30-second timeout and a 5 MiB decompressed response limit
   enforced while reading, reject malformed XML, and expose only safe errors.
   Do not leak query tokens through exception messages/chaining/logging.
7. Preserve existing template callers until T-03. Add actual client tests and
   a CI pytest job that fails on real test failures or no tests collected.

### TDD behaviors and concrete evidence

Public seam: client HTTP request/response-to-schedule/error, with an external
HTTP fixture rather than private-parser mocks.

- A Berlin winter day requests 23:00Z-to-23:00Z UTC boundaries; 100 EUR/MWh
  yields 0.1 EUR/kWh and -50 yields -0.05, not a clamped or cent-based value.
- A two-hour PT15M A03 period with price 100 at position 1 and 200 at position 5
  yields four 0.1 and four 0.2 quarter-hour intervals. The corresponding
  missing-position A01 input is incomplete, not forward-filled.
- Spring 2026-03-29 spans 2026-03-28T23:00Z to 2026-03-29T22:00Z;
  autumn 2026-10-25 spans 2026-10-24T22:00Z to 2026-10-25T23:00Z.
  Assert full coverage and distinct aware instants, including 92/100
  quarter-hours, not counts alone.
- Explicit no-matching-data acknowledgment (including HTTP 200) differs from
  code 999 with malformed-request text. Test unknown rejection, 429,
  transport failure, conflicting series and invalid metadata.
- Use a synthetic marker token and prove it is absent from observable errors
  and logs. A response above the 5 MiB limit fails explicitly before parsing.
  No real data/token is committed.

Run `python -m pytest -q tests/test_price_client.py` plus Ruff checks.
Repeat on the merged result. Confirm the new pytest CI invocation actually
collects the suite when authorized CI access is available.

**Expected files:** additive price client/model, `tests/test_price_client.py`,
focused shared fixtures and test CI. No sample platform migration yet.

## T-03 - Configure the real integration and show its first price

**Stories:** US-01; US-03 current price and lifecycle; US-06 domain identity.
**Prerequisites:** T-02.
**Outcome:** An operator can configure Grid Price and see a correctly timed
current wholesale price through the real Home Assistant lifecycle.
**Kind:** code; coherent template conversion.

### Acceptance criteria

1. Convert the tracked component to the sole `grid_price` integration. Migrate
   all directly dependent domain/import/manifest/runtime/config references.
   Remove sample JSONPlaceholder/write/switch behavior and obsolete sample API
   after all its callers have migrated.
2. Token/DE-LU UI configuration validates the price request; valid no-data is
   not invalid authentication. Stable market IDs prevent duplicates.
3. Reauthentication updates credentials without replacing identities; invalid
   credentials prompt reauthentication, transient setup failures retry.
4. Expose a current-price sensor with correct currency/kWh unit and safe scalar
   attributes. Its interval validity is checked at exact boundaries; schedule
   local expiry/advancement without requiring a boundary HTTP call.
5. Share coordinator/client/runtime data. Setup/reload/unload remove and recreate
   timers/listeners exactly once; no half-renamed or writable sample entities.
6. Keep the implementation green without persistence or advanced-feature stubs.
   Offline setup without usable data retries; resilient restoration arrives
   in T-04.

### TDD behaviors and concrete evidence

Public seam: Home Assistant flow results, registered entities and lifecycle.

- Valid configuration creates one DE-LU entry/current sensor; a second token
  for the same market does not create a second entry.
- Explicit authentication failure, connection failure, rate limit and valid
  no-data yield distinct flow outcomes.
- With known adjacent synthetic intervals, the current sensor switches at the
  exclusive end/inclusive next start without an extra upstream request.
  Without a following interval it becomes unavailable, not a carried price.
- Token replacement retains entry/entity IDs. Reload/unload leaves no duplicate
  callbacks/entities and no sample switch.

Run one combined command:
`python -m pytest -q tests/test_price_client.py tests/test_config_flow.py tests/test_lifecycle.py tests/test_sensor.py`,
plus Ruff and the available hassfest path.
Repeat relevant checks on the merged result.

**Expected files:** integration conversion, flow/setup/current sensor/English
text, configuration logger reference, focused Home Assistant tests.

## T-04 - Make refresh and storage offline-first

**Stories:** US-05 refresh/recovery; US-07; validity ADR.
**Prerequisites:** T-03.
**Outcome:** Known valid prices survive transient fetch failures and offline
restarts while refresh/storage problems remain explicit.
**Kind:** code.

### Acceptance criteria

1. Use a versioned Home Assistant `Store` cache, bounded to relevant current/
   next delivery days, with zone/units/coverage/last-success metadata but no
   token or raw bodies. Persist updates asynchronously; remove on entry removal,
   not ordinary unload.
2. Validate restored identity/schema/intervals, discard expired coverage, and
   attempt upstream recovery after invalid storage. Initialization/restoration
   never counts as a newly successful refresh.
3. Current price stays usable during transient failure only while covered.
   Expose separate refresh health and last-success timestamp plus safe error
   category. Storage failures are reported separately from successful HTTP
   retrieval; do not claim persistence succeeded.
4. Normal refresh is hourly; refresh every 15 minutes while tomorrow is absent/
   partial, independent of a fixed publication hour. Use a 30-second request
   timeout. No overlapping refreshes or sensor-specific polling.
5. On 429, wait at least ten minutes and honor valid longer Retry-After advice.
   For transient network/server failures use bounded exponential backoff
   starting at one minute, capped at one hour, with jitter; scheduled/manual
   refresh cannot bypass active rate-limit backoff.
6. Valid no-data remains a publication outcome; unclassified rejection is an
   error. Authentication triggers reauthentication and stops unauthorized
   retry loops. Recovery resets failure health only after a real successful
   fetch; known coverage remains bounded by its delivery times.
7. Midnight and interval expiry work offline; all refresh/storage/timer cleanup
   is correct on unload/removal.

### TDD behaviors and concrete evidence

Public seam: Home Assistant lifecycle/current entity and health observations,
using framework storage and controlled clock/upstream boundaries.

- Restart offline from yesterday's saved tomorrow schedule: it is now today's
  correct price, with original last-success time and failed current refresh
  health. Advancing beyond cached coverage makes price unavailable.
- Absent/corrupt/wrong-zone/unsupported-version storage cannot yield a valid
  price; successful upstream recovery resumes operation with a safe cache
  warning/error record. Test storage-write failure without a false saved claim.
- A synthetic 429 with 20-minute retry advice prevents requests until that
  boundary; without advice, ten-minute backoff applies. Controlled clock tests
  verify the 15/60-minute schedule and bounded retry behavior without sleeps.
- Failed refresh leaves valid current coverage usable; later successful fetch
  updates corrected prices and clears refresh failure. Reauthentication does
  not create duplicate timers or unauthorized retries.
- Ordinary unload/reload retains usable storage; entry removal deletes only its
  own cache and pending callbacks.

Run
`python -m pytest -q tests/test_lifecycle.py tests/test_refresh.py tests/test_sensor.py`
plus Ruff. Repeat on the merged result; include client tests if error/client
contracts change.

**Expected files:** coordinator, storage/runtime/lifecycle, health reporting,
English text, `tests/test_refresh.py` and focused lifecycle tests.

## T-05 - Add next price, daily statistics and tomorrow availability

**Stories:** US-03; US-05 tomorrow availability.
**Prerequisites:** T-04.
**Outcome:** Scalar entities present correct next/daily values and complete
tomorrow availability across boundary, missing-data and outage cases.
**Kind:** code.

### Acceptance criteria

1. Add next price and today's minimum, maximum and duration-weighted average
   without large schedule attributes.
2. Next means contiguous next interval, including across midnight; absent
   coverage is unavailable. Daily statistics require a complete delivery day.
3. Add tomorrow-data availability: on for a complete next Berlin day, off for
   known absent/partial publication. A cached indication during fetch failure
   remains distinguishable through refresh health.
4. Recompute scalar values and tomorrow identity at Berlin midnight using
   cached data and local timers, independently of host time zone or HTTP success.
5. Preserve signed amounts, precision, stable entity identity and proper
   unload cleanup.

### TDD behaviors and concrete evidence

Public seam: entity states and request counts with controlled time.

- Complete 24-hour fixture: first hour at 0.1 EUR/kWh, remaining 23 hours as
  quarter-hours at -0.05. Minimum -0.05, maximum 0.1, weighted mean -0.04375.
  A simple average of the 93 points would be wrong.
- Partial-day input leaves statistics unavailable; a gap leaves next price
  unavailable rather than choosing the next distant record.
- Last today's interval advances to cached tomorrow's first price at midnight.
  All daily/availability values refer to the new delivery dates, including
  DST and a Home Assistant host time zone different from Berlin.
- Valid no-data/partial publication and failed refresh produce different health
  contexts; no expiry/boundary update increases upstream request count.

Run
`python -m pytest -q tests/test_sensor.py tests/test_binary_sensor.py tests/test_refresh.py`
plus Ruff. Repeat on the merged result.

**Expected files:** sensor/binary-sensor platform, descriptions/constants/
English text and focused entity tests.

## T-06 - Expose cached schedules through a response action

**Stories:** US-04.
**Prerequisites:** T-04.
**Outcome:** Automations can retrieve today's or tomorrow's verified schedule
through an explicit, documented Home Assistant response contract.
**Kind:** code.

### Acceptance criteria

1. Register `grid_price.get_prices`, requiring `config_entry_id` and `day`
   (`today`/`tomorrow`), with JSON-serializable response data and `services.yaml`
   descriptions. Validate that the entry belongs to this integration and is
   loaded; no implicit fallback target.
2. Response fields:
   `zone`, `delivery_date`, `timezone`, `currency`, `unit`, `status`,
   `refresh_status`, `last_successful_refresh`, `error_category`, `intervals`.
   Zone is `DE_LU`; timezone is `Europe/Berlin`; unit is source-currency/kWh.
   Each interval contains UTC ISO 8601 `start`, `end` and a finite numeric
   `price`, sorted by start with half-open semantics.
3. `status` is `complete`, `partial` or `no_data`; no_data requires a valid
   explicit upstream no-matching-data outcome for that day.
   `refresh_status` is `ok`, `pending` or `error`; last-success/error category
   may be null when no such event exists. Failed refresh can accompany a
   usable cached schedule, never a fabricated successful retrieval.
4. Invalid/unloaded targets, invalid days or lack of a usable day snapshot
   following retrieval failure raise explicit translated action errors.
5. Use cache only. Repeated action calls never initiate upstream traffic.
   Register independently of loaded entries so missing/unloaded entry errors
   are meaningful and automations remain describable.

### TDD behaviors and concrete evidence

Public seam: registered Home Assistant service/action call with response.

- Assert complete response shape and literal UTC/price values, including
  negative amounts and midnight date selection.
- Explicit no-data yields empty intervals with no_data status; partial
  published coverage yields only verified intervals with partial status.
- Offline restored data returns error refresh health and original last-success
  time, not an empty success fallback.
- Wrong/missing/unloaded entry and invalid day raise explicit errors.
  Repeated valid calls leave request count unchanged; marker token is absent
  from all response/error/log data.

Run `python -m pytest -q tests/test_services.py tests/test_refresh.py`
plus Ruff. Repeat on the merged result.

**Expected files:** services module/registration, `services.yaml`, constants/
English text and `tests/test_services.py`.

## T-07 - Prepare distributable packaging

**Stories:** US-06 packaging.
**Prerequisites:** T-03.
**Outcome:** Manual/HACS-ready packaging describes the real single integration
without template ownership or branding exceptions.
**Kind:** configuration/assets; no behavior tests.

### Acceptance criteria

1. Verify manifest domain/name/owner/documentation/issue/version metadata and
   HACS metadata against the chosen repository and preserved minimum runtime.
2. Only `grid_price` is distributed; all runtime requirements are contained in
   its component directory. Do not delete ignored user bytecode as cleanup.
3. Add an original project icon that does not imply ENTSO-E endorsement; verify
   current accepted asset location/format against the pinned validator.
4. Remove the template's HACS brands-ignore exception after assets satisfy the
   requirement. Keep the explicit private-repository validation gate from T-01.
5. No automatic public-repository creation, visibility changes, HACS
   default-list submission or release publication.

### Completion evidence

Inspect installed/distributable structure; validate JSON/YAML and image
format/dimensions with existing tooling; run available hassfest/HACS packaging
validators. If private access prevents HACS validation, record the unavailable
check and exact owner action needed, not a passing result. Repeat available
packaging checks after merge. Add/run no tests for this configuration-only work.

**Expected files:** manifest/HACS metadata, original brand assets, focused
validation workflow settings.

## T-08 - Write operator installation and usage documentation

**Stories:** US-06 documentation; explains US-01 through US-07.
**Prerequisites:** T-05, T-06, T-07.
**Outcome:** Operators have accurate setup, usage and recovery instructions for
the implemented integration.
**Kind:** documentation; no behavior tests.

### Acceptance criteria

1. Replace template README usage with actual manual installation, token
   onboarding, supported DE-LU market, preserved runtime requirements and
   conditional public HACS custom-repository instructions.
2. Explain native intervals, UTC versus Berlin delivery days, negative prices,
   source-currency/kWh conversion, wholesale-only meaning, daily statistics,
   cached validity versus health and offline restart behavior.
3. Include a pasteable response-variable automation example that checks
   complete schedule and refresh context and handles absence/failure without
   turning unavailable prices into zero. No device control is added to runtime.
4. Document no-data/authentication/rate-limit/cache/ambiguity failures and
   recovery, attribution/no-endorsement, operator data-rights responsibility
   and no project-hosted relay.
5. Align all examples with actual action/entity IDs/contracts and link to the
   epic, approved stories and research. No credentials or real captured price
   fixtures appear in documentation.

### Completion evidence

Review links, examples and YAML/schema syntax against the implemented public
interfaces and cited sources. Exercise documentation steps against the already
running integration where available, recording any credential/access blockers.
Repeat consistency review after merge; no tests are added/run for prose.

**Expected files:** README and directly related contributor/usage instructions.

## T-09 - Complete whole-epic review and repeatable demo

**Stories:** shared definition of done; US-06 demo.
**Prerequisites:** T-08.
**Outcome:** The integrated epic is reviewed against its approved spec and has
a repeatable, verified operator demonstration.
**Kind:** final integration/review gate and documentation.

### Acceptance criteria

1. Invoke the available code-review skill for the whole integration diff from
   the recorded actual starting commit, against approved stories/tickets.
   Save findings and resolutions in `code-review.md` in this epic.
2. Address actionable findings through isolated worktree commits, serialized
   merges, relevant merged-result checks and cleanup. Use TDD for behavioral
   fixes; update/approve the whole plan before any scope change. Record
   corrective branches/revisions as part of this ticket's evidence.
3. Run the final integration suite, Ruff and available packaging checks on
   the actual integrated revision. Do not declare completion on review alone.
4. Write `demo.md` covering every operator-visible story: prerequisites,
   revision, values defined once, pasteable commands/UI steps, expected
   checkpoints, failure/recovery paths and repeatable cleanup.
5. Run the demo from its stated starting conditions. Record revision/results;
   mark live ENTSO-E/token/public-HACS steps awaiting operator verification
   when access is unavailable, with precise requirements.
6. Clean up only merged workflow worktrees/branches after preserving all reports.
   No mandatory operator sign-off was requested for this epic.

### Completion evidence

Final integration gate:

```bash
python -m pytest -q tests
python -m ruff check .
python -m ruff format . --check
```

Record available hassfest/HACS validation results separately, plus executed
demo checkpoints and unavailable live checks. These verify integrated code;
do not add artificial tests for review prose/demo text.

**Expected files:** epic `code-review.md`, `demo.md`, committed report and any
approved corrective implementation/test changes.

## Status and merge record

| Ticket | Status | Assigned worktree/branch | Verified merge SHA |
| --- | --- | --- | --- |
| T-01 | Complete; merged-result local checks passed | cleaned up after verification | `1427031906004c5c1cb77eb01032202c913f204f` |
| T-02 | Implemented; 62 client tests and local checks passed; awaiting merge verification | `E:\git\ha-grid-price-t-02`, `ticket/entsoe-day-ahead-prices-t-02` | none |
| T-03 | Approved; not started | none | none |
| T-04 | Approved; not started | none | none |
| T-05 | Approved; not started | none | none |
| T-06 | Approved; not started | none | none |
| T-07 | Approved; not started | none | none |
| T-08 | Approved; not started | none | none |
| T-09 | Approved; not started | none | none |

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
