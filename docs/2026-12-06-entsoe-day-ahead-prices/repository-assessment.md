# Repository assessment and Home Assistant approach

Recorded: 2026-12-06. Planning baseline: `main`, commit `09b4d86`.
Status: supporting the story set approved on 2026-12-06;
the derived ticket/verification plan was separately approved on 2026-12-06.
Implementation has not been requested.

## Existing template

- The tracked integration is `custom_components/integration_blueprint`.
  Its API reads a sample JSONPlaceholder post and can change its title; it does
  not retrieve electricity data. The current sensor displays the post body.
- The UI flow takes username/password and derives identity from the username.
  ENTSO-E token access and bidding-zone identity require replacement, not merely
  renaming the integration.
- Setup already shares an HTTP session, creates runtime data, performs a first
  coordinator refresh, and forwards sensor, binary-sensor and switch platforms.
  Reuse the lifecycle pattern; remove the sample switch/write behavior.
- The coordinator distinguishes authentication, rate-limit and general client
  errors. The sample API's broad exception handler and inclusion of exception
  strings must not be copied into token-bearing requests.
- The existing development environment and lint CI use Python 3.14.
  `requirements_dev.txt` and `hacs.json` specify Home Assistant 2026.6.4;
  `hacs.json` also specifies HACS 2.0.5. Do not raise these minimums incidentally.
- Ruff is already configured. CI has Ruff format/check, hassfest and HACS
  validation, but no test suite or pytest dependency.
- Development scripts are Bash scripts for the Debian devcontainer. Use that
  Linux environment for Home Assistant integration tests and runtime demos;
  Windows shell execution alone is not equivalent runtime verification.
- `custom_components/grid_price` currently contains only ignored bytecode
  caches, not source code. Do not infer an existing implementation or delete
  these user-environment artifacts as part of planning.
- No earlier epic, glossary or ADR was found. Git status was clean at inspection.
  Cross-session cloud history was unavailable; local history identified only
  this planning session.
- Existing baseline CI is not green:
  [Lint run](https://github.com/ThomasPiskol/ha-grid-price/actions/runs/47646654442)
  and the hassfest job in
  [Validate run](https://github.com/ThomasPiskol/ha-grid-price/actions/runs/47646654414)
  failed during checkout with "Repository not found", before their checks ran.
  The HACS job explicitly rejected this private repository. These are
  pre-existing validation/access blockers, not test failures caused by this plan.
  Do not infer that lint or hassfest itself failed, or change visibility.

Evidence: the repository's [README](../../README.md),
[API](../../custom_components/integration_blueprint/api.py),
[config flow](../../custom_components/integration_blueprint/config_flow.py),
[setup](../../custom_components/integration_blueprint/__init__.py),
[coordinator](../../custom_components/integration_blueprint/coordinator.py),
[sensor](../../custom_components/integration_blueprint/sensor.py),
[development dependencies](../../requirements_dev.txt),
[devcontainer](../../.devcontainer.json), [HACS metadata](../../hacs.json),
[lint CI](../../.github/workflows/lint.yml),
[validation CI](../../.github/workflows/validate.yml) and
[Ruff configuration](../../.ruff.toml).

## Confirmed product direction

The user selected:

- Germany/Luxembourg only for the first release.
- Current price, next price, today's minimum/maximum/time-weighted average,
  today/tomorrow schedules, and tomorrow-data availability.
- Wholesale prices in source currency per kWh; no taxes, supplier fees or
  currency conversion.
- HACS-compatible custom integration and manual installation.
- A response-returning action for schedules, with scalar sensors rather than
  large schedule attributes.
- Already-fetched intervals remain usable during temporary refresh failures,
  but only while they actually cover their stated times; expose refresh health
  separately.
- Persist bounded price schedules across Home Assistant restarts so valid
  known prices can remain usable when restarting during an outage.
- Prepare HACS-compatible packaging; public distribution and HACS action
  validation await an owner-controlled public repository.

The user confirmed shared understanding, Europe/Berlin delivery days and the
proposed public test seams. The complete `user-stories.md` and supporting
artifacts were subsequently presented and approved as a whole on 2026-12-06.
The derived ticket/verification plan subsequently received its own whole-set
approval. This approval completes planning, not implementation.

## Proposed structure

Convert the template to the `grid_price` domain and the display name Grid Price.
Keep one integration directory. Prefer a small typed price client/model behind
the Home Assistant adapter; dependency selection depends on
[ENTSO-E research](research.md).

```text
ENTSO-E HTTP/XML
  -> asynchronous client and normalized price schedules
  -> one coordinator per bidding-zone entry
  -> scalar price/availability/refresh-health entities
  -> cached schedule response action
```

Use the bidding zone's stable identity, never its API token, for entry/entity
unique IDs. UI configuration supplies a password-style API token field.
Reauthentication replaces a token without replacing entity identities.

Keep remote fetching separate from local time advancement: a price already
known must change at its interval boundary without an HTTP call. Tomorrow's
schedule becomes today's at Berlin midnight. Unload must remove listeners and
timers.

Use Home Assistant's storage facilities for a versioned, bounded schedule cache,
not custom filesystem handling. Restore validated schedules before remote
refresh; retain their original delivery dates and last-success timestamp.
Restoration is not evidence of a successful current refresh. Do not persist the
API token or raw responses with the price cache. Discard expired coverage and
report corrupt/incompatible cache data explicitly while attempting recovery
from ENTSO-E.

The built-in coordinator's default unavailable-on-refresh-failure behavior
does not meet the selected cached-data behavior by itself. Plan explicit,
tested validity and refresh-health handling instead of catching an error and
returning stale data as a successful refresh.

For a complete daily schedule, calculate minimum/maximum and a duration-weighted
average. A partial day must not produce apparently complete daily statistics.
Treat expiry, missing publication, malformed responses, authentication failures
and connection/rate-limit failures as distinct outcomes.

## Home Assistant guidance and prior art

Sources accessed 2026-12-06:

- [Fetching data](https://contributors.home-assistant.io/core/integrations/fetching-data/):
  share polling through `DataUpdateCoordinator`, use first refresh during
  setup, and map authentication failures to reauthentication. Its default
  failure handling marks coordinator entities unavailable.
- [Sensor entities](https://contributors.home-assistant.io/core/entities/sensor/):
  native values carry a declared unit; avoid large frequently changing state
  attributes because recorder writes them with state changes. Decide the
  price sensor's device/state classes against the pinned runtime rather than
  assuming that an energy-price unit is an energy quantity.
- [Config flows](https://contributors.home-assistant.io/core/integrations/config-flow/):
  validate configuration and use stable unique IDs to prevent duplicates.
- [Actions](https://contributors.home-assistant.io/core/integrations/actions/):
  response data is a JSON-serializable dictionary; describe the action in
  `services.yaml`, require an explicit target, and surface validation failures.
  Prefer registration during integration setup, independent of loaded entries.
- [Diagnostics](https://contributors.home-assistant.io/core/integrations/diagnostics/):
  exclude or redact secrets. A safe small diagnostic payload can expose zone,
  coverage, last successful refresh and classified errors, not raw token-bearing
  request URLs or response bodies.
- [Nord Pool integration](https://www.home-assistant.io/integrations/nordpool/):
  existing Home Assistant prior art includes current/next prices, daily
  statistics, tomorrow availability and response-returning schedule actions.
  Its source is not ENTSO-E; its polling cadence and publication assumptions
  must not be copied as ENTSO-E facts.
- [HACS integration requirements](https://www.hacs.xyz/docs/publish/integration/):
  distribute one integration directory with required manifest metadata and
  brand assets. HACS compatibility is not a promise of default-list acceptance.
  Current CI ignores brands; plan an original project icon and validation
  without that exception rather than claiming publication readiness.
  The current repository is private and the existing HACS action rejects it;
  packaging review can proceed, but successful public validation/distribution
  requires an owner-controlled public repository. This was explicitly accepted
  as a delivery limitation.
- [Pinned Home Assistant core source](https://raw.githubusercontent.com/home-assistant/core/2026.6.4/homeassistant/core.py):
  the repository's runtime uses Voluptuous. The live contributor documentation
  now shows Probatio in examples. Check APIs against 2026.6.4 when implementing;
  do not paste newer examples or upgrade dependencies to make them work.
- [Pinned storage helper](https://github.com/home-assistant/core/blob/2026.6.4/homeassistant/helpers/storage.py):
  use the public `Store` interface and its versioned asynchronous operations.
  Do not depend on its internal store manager. The guessed contributor storage
  page returned 404, so the owning pinned source is the reference.

The old diagnostics documentation URL redirected to the contributor homepage;
the specific contributor diagnostics page above was then retrieved. The
Home Assistant `/integrations/entsoe/` URL returned 404; this is not evidence
that no third-party ENTSO-E integration exists.

## Verification strategy proposed for approval

Use the available TDD skill, one failing behavior test followed by the minimal
implementation, at these agreed public boundaries:

1. **ENTSO-E client**: requests plus XML/acknowledgment responses observed as
   typed schedules/errors. Cover units, interval resolution, market-day/DST
   boundaries, incomplete publication and error classification. An external
   HTTP fixture is a seam substitute, not a mock of internal parser helpers.
   This does not establish live API reliability or access rights.
2. **Home Assistant interfaces**: config-flow results, entity state and
   response-action data, with controlled clocks and upstream responses. Cover
   interval rollover, cached validity, duplicate prevention, reauthentication,
   restart and unload. This does not verify frontend appearance.

Ticket planning must specify concrete fixture examples, observable expected
values, relevant pytest selectors and merged-result checks. Introduce compatible
test dependencies and a CI test job only as approved implementation work.

Keep existing Ruff checks and hassfest/HACS checks. Documentation work needs
source/link/consistency review, not new tests or a runtime dependency install.
Configuration-only work needs its planned validators, not synthetic tests.
No tests, lint suite, Home Assistant runtime or live ENTSO-E requests were run
during this documentation-only assessment.

## Sequencing and approval gates

1. Research the upstream data and access requirements.
2. Review and approve the complete user-story set and its verification seams.
3. Commit the approved stories and supporting research from this session.
4. Derive and approve `tickets.md`, including a Mermaid dependency graph,
   concrete verification, and shared-code conflicts; commit it before coding.
5. Record the integration branch and starting commit. Implement approved ready
   tickets sequentially with TDD in the existing checkout; the main agent
   performs all writes and verification on that branch. Do not create or use
   worktrees or per-ticket branches. Subagents may only return read-only
   research/review findings, per the [repository policy](../../AGENTS.md).
6. Review the whole epic, resolve findings, and write/run an operator demo.

The original [ticket plan](tickets.md) was approved. Its workflow/path revision
was committed as `8e6fe2e` without changing scope, IDs or dependencies; this
review's revision is recorded in the [ticket plan](tickets.md).
There are no new implementation assignments or epic-completion claims in this
migration.

## Research recovery and reconciliation

The research agent collected a report but its shell save remained blocked by
a permission request that was not visible to the operator. After explicit
operator authorization, the main agent recovered the already-collected text
from session history and saved [research.md](research.md) with the normal
file-edit tool. No additional background researcher was launched.

The compiled report corrects an important draft mistake: acknowledgment code
999 alone does not mean no-data. It also excludes unselected recommendations
(Austria, arbitrary EICs, schedule attributes, alternate price units and
historical querying) and distinguishes limited-source evidence from API facts.
Ambiguous auction candidates fail explicitly rather than relying on an
unverified classification selector.
