# ENTSO-E day-ahead prices

Status: **Approved as a whole set on 2026-12-06.**
Epic ID: `entsoe-day-ahead-prices`.
Planning baseline: `09b4d86` on `main`.

## Problem statement

As a Home Assistant operator in the Germany/Luxembourg bidding zone, I need
trustworthy wholesale day-ahead electricity prices and delivery schedules so
I can observe prices and build my own price-aware automations. The existing
repository is a demonstration template, not an electricity-price integration.

Use the [project vocabulary](../GLOSSARY.md),
[upstream research](research.md) and
[repository assessment](repository-assessment.md) as planning context.
The [validity/refresh-health decision](../adr/0001-separate-price-validity-from-refresh-health.md)
records the selected cached-data behavior.
Research recommendations are not automatically approved scope.

## Out of scope

- Other bidding zones, historical Germany/Austria pricing, and arbitrary EIC
  inputs in the first release.
- Supplier-specific tariffs, taxes, network charges, exchange-rate conversion,
  billing, intraday markets and consumption forecasts.
- Controlling devices, optimization algorithms, custom dashboard cards and
  automatic scheduling of appliances.
- Historical-price querying/backfill, unbounded offline history and long-term
  statistics import. Existing normal Home Assistant recording is not disabled
  by this scope.
- A new Home Assistant app/add-on, Core submission, HACS default-list
  acceptance or Marketplace submission.
- Raising the template's Home Assistant/Python minimums, unrelated dependency
  modernization and general template cleanup.

## Shared acceptance requirements

- This is a read-only `grid_price` custom integration with display name
  **Grid Price**. It uses ENTSO-E as the source and requires the operator's
  own API token.
- Initial market: Germany/Luxembourg. "Today" and "tomorrow" mean delivery
  days in `Europe/Berlin`, even if Home Assistant uses another time zone.
- Preserve the source's native price intervals; do not assume 24 hourly prices,
  resample to hourly prices, invent missing intervals or clamp negative values.
- Price interval boundaries are timezone-aware instants, represented as UTC
  ISO 8601 timestamps in schedule responses. Interval start is inclusive;
  interval end is exclusive.
- Prices are in source currency per kWh. Convert a source amount per MWh by
  dividing by 1,000 without prematurely rounding stored/calculated values.
  For example, 100 EUR/MWh is 0.1 EUR/kWh; -50 EUR/MWh is -0.05 EUR/kWh.
- A complete delivery day has uninterrupted, nonconflicting coverage from
  local midnight to the next local midnight. Daylight-saving days are not
  forced into 24 elapsed hours.
- API token values, authenticated request URLs and raw upstream bodies must
  not leak through logs, errors, entities, schedule responses or diagnostics.
  Safe error categories and refresh failures remain visible.
- Unavailable prices are not zero prices. Expired intervals are never carried
  forward. Incomplete/absent publication and failed retrieval are distinct.

## US-01 - Configure a stable market integration

**Outcome:** As an operator, I can configure my ENTSO-E access through the
Home Assistant UI and replace credentials without losing my entities.

### Acceptance criteria

1. The flow presents Germany/Luxembourg and a password-style token field, with
   an explanation of where to obtain ENTSO-E API access.
2. Validation checks a real price request for the configured market rather than
   a sample website. Invalid authentication, connection errors and rate limits
   give distinct actionable results; valid no-data responses are not reported
   as invalid credentials.
3. Only one entry for the bidding zone can be configured. Entry and entity
   identities depend on stable market identity, not token values.
4. Revoked/invalid credentials trigger reauthentication. Successful replacement
   resumes fetching without duplicate entries or changed entity identities.
5. Reload, Home Assistant restart and removal use the normal config-entry
   lifecycle. On an offline restart, validated persisted coverage can be used
   under US-07; without usable cached coverage, setup retries and does not invent
   current prices.

**Behavior-level evidence:** Observe successful, duplicate and failed UI flow
results, token replacement with unchanged entity IDs, and setup/unload/reload
through the Home Assistant test interface with external HTTP responses.

## US-02 - Retrieve reliable delivery-day schedules

**Outcome:** As an operator, I receive correctly interpreted prices for today's
and tomorrow's market delivery days, including unusual calendar and market data.

### Acceptance criteria

1. Request ENTSO-E day-ahead prices for the verified Germany/Luxembourg zone
   (`10Y1001A1001A82H`) and the UTC windows corresponding to the two Berlin
   delivery days. Use the documented A44/day-ahead-contract filters.
2. Decode the supported upstream XML documents into ordered typed intervals,
   retaining source currency, price and actual start/end instants.
3. Support native 15-, 30- and 60-minute resolution decoding, including
   sequential A01 and change-point A03 curves; support multiple periods and
   series. Decode A03 blocks according to their documented duration, but never
   fill a missing A01 point as though it were published.
   Reject unsupported or inconsistent currency/unit/curve/resolution data
   explicitly instead of guessing.
4. Handle spring-forward and fall-back days, including repeated local-clock
   times that are distinct UTC instants.
5. Classify no-data acknowledgments separately from authentication, rate-limit,
   transport, upstream-server and invalid-document failures. Code 999 alone
   is not sufficient evidence of no-data; require an explicit documented
   no-matching-data reason.
6. Detect incomplete coverage and conflicting intervals; never declare a
   partial or conflicting schedule complete. Identical duplicated intervals
   do not produce duplicated output.
7. Subsequent successful fetches update corrected prices without changing the
   interval/currency contract.
8. Validate market/contract/metadata when selecting series. Identical
   duplicates may be deduplicated, but conflicting auction candidates produce
   explicit ambiguity errors. Do not average them or apply an unverified
   classification-position filter.

**Behavior-level evidence:** Through the public client, known XML/HTTP fixtures
yield independently specified UTC intervals and numeric prices. Fixtures cover
native resolution, negative prices, multiple periods, DST, duplicates/conflicts,
partial coverage and acknowledgment/error classification. No live token is
required in automated tests.

## US-03 - Observe current, next and daily prices

**Outcome:** As an operator, I can see useful scalar market prices without
fetching schedules myself.

### Acceptance criteria

1. Create current-price and next-price sensors plus today's minimum, maximum
   and duration-weighted-average sensors, with source-currency/kWh units and
   clear wholesale-only descriptions.
2. Current price is the interval containing now. Next price is the contiguous
   following interval, including tomorrow's first interval when available.
   If no matching interval is known, the respective sensor is unavailable.
3. Price entities advance at known interval boundaries using local timers and
   cached schedules; a boundary update itself causes no upstream HTTP request.
4. Minimum, maximum and average are calculated only from a complete today's
   schedule. The average is weighted by elapsed interval duration, not the
   number of points; partial-day statistics are unavailable.
5. At Berlin midnight, the cached tomorrow schedule becomes today without
   waiting for a successful remote request. Yesterday's daily values do not
   remain today's values.
6. All timer/listener resources are released on unload and recreated once
   on reload. No sample write/switch entities remain.

**Behavior-level evidence:** Observe entity states with a controlled clock at
interval boundaries and midnight, including missing-next and incomplete-day
cases. Use independently worked mixed-duration prices to verify the daily
average and assert no extra HTTP call at cached-data rollover.

## US-04 - Use schedules in automations

**Outcome:** As an operator, I can obtain today's or tomorrow's schedule as
structured action response data without large sensor attributes.

### Acceptance criteria

1. Provide `grid_price.get_prices` with required `config_entry_id` and
   `day` (`today` or `tomorrow`). It returns data through Home Assistant's
   response-action mechanism, including Developer Tools > Actions.
2. Use a documented JSON-serializable response with market identity, requested
   delivery date, time zone, currency/unit, schedule status
   (`complete`, `partial`, `no_data`), refresh health/last-success time and
   an `intervals` list of objects containing `start`, `end` and `price`.
3. A valid upstream no-data result produces explicit `no_data` status and an
   empty list; a partial valid schedule produces `partial` status and only
   verified intervals. Neither masquerades as a complete schedule.
4. Invalid day/entry inputs, unloaded entries and an absence of any valid
   snapshot after retrieval failure produce explicit action errors, not a
   success-shaped empty schedule. During a refresh failure, cached responses
   carry failed refresh health and their actual coverage status.
5. The action reads only the cache; repeated calls do not trigger ENTSO-E
   requests. Scalar sensor attributes do not contain the full schedules.

**Behavior-level evidence:** Call the registered action through Home Assistant;
assert independently expected payload fields and UTC intervals for complete,
partial and no-data results, explicit invalid-target errors, and unchanged
request count across repeated calls.

## US-05 - Distinguish publication from refresh failure

**Outcome:** As an operator, I know whether tomorrow's prices are ready and
whether fetching works, without losing valid known prices unnecessarily.

### Acceptance criteria

1. Provide a tomorrow-data-availability binary sensor. It is on only when the
   next Berlin delivery day's schedule is complete; valid absent/partial
   publication makes it off, not an integration authentication error.
2. Fetch today/tomorrow on startup and refresh them on a documented bounded
   schedule. Retry absent/partial tomorrow publication without assuming a
   guaranteed publication hour. Share remote requests across entities.
3. Honor verified upstream rate limits/backoff, avoid overlapping requests,
   and use bounded timeouts. Errors do not lead to tight polling loops.
4. Retain verified cached coverage during temporary fetch failures.
   Current/next prices remain usable only for intervals actually known, and
   complete daily statistics remain usable only for the corresponding day.
5. Expose refresh health separately, including a safe failure category and last
   successful refresh time. Failure is not recorded as a successful refresh.
   A stale cached "tomorrow available" result must be distinguishable from a
   successful recent retrieval through that health indication.
6. Retry/recovery restores refresh health and updates schedules. At a date
   boundary, old tomorrow availability is recalculated for the new tomorrow.
   Missing future coverage never extends yesterday's prices.
7. Authentication failure explicitly prompts reauthentication and stops
   unauthorized retry loops; known coverage still obeys its time validity.

**Behavior-level evidence:** Observe health and price/availability states
together during no-data publication, rate limiting, connection failure,
recovery, credential revocation and midnight rollover; verify request counts
and controlled-clock retry timing.

## US-06 - Install and operate a documented integration

**Outcome:** As an operator, I can install the real integration and exercise
every supported feature with clear access and data limitations.

### Acceptance criteria

1. Manual installation and HACS custom-repository installation are documented,
   with HACS installation explicitly requiring an owner-controlled public
   repository. Do not change repository visibility as implementation work.
   The repository distributes one `grid_price` integration with correct
   manifest/HACS metadata, English UI text and an original project brand icon.
2. Replace template usage instructions with token onboarding, market/time-zone
   semantics, units, supported features, limitations and troubleshooting.
   State that wholesale prices exclude taxes/fees and do not calculate bills.
3. Include a pasteable automation example using `response_variable`, requiring
   a complete schedule before scheduling, and handling missing publication or
   failed refresh explicitly. No example treats an unavailable price as zero.
4. Document the upstream data source and applicable attribution/reuse
   constraints. Do not publish real tokens or redistribute captured price
   data without establishing permission; prefer synthetic protocol fixtures.
5. Provide an epic demo covering setup, scalar prices, schedule retrieval,
   tomorrow availability, missing publication, failure/recovery and cleanup.
   Record the tested revision and results; flag token-dependent live steps
   awaiting operator verification if credentials/access are unavailable.

**Non-test evidence:** Inspect distributable structure and metadata; pass planned
hassfest and available packaging checks. Record HACS action validation and
public distribution as awaiting an owner-controlled public repository if still
private; do not report them as passed. Review links and instructions against
cited sources; run the documented demo as far as available access permits.
Documentation and configuration work itself does not require artificial unit
tests.

## US-07 - Recover valid prices after an offline restart

**Outcome:** As an operator, I can restart Home Assistant during an upstream
outage without losing price intervals that were already retrieved and are
still valid.

### Acceptance criteria

1. Persist a versioned, bounded cache of the current and next delivery-day
   schedules, market identity and last successful refresh time using Home
   Assistant's storage facilities. Store no API token or raw request/response.
2. On startup, validate cache identity, schema, units and interval coverage.
   Restore only data relevant to today's/tomorrow's Berlin delivery days;
   yesterday's cache must never become a current price.
3. If a remote refresh fails after restoration, expose the actual failure
   while valid cached prices remain usable. A restored timestamp must not be
   replaced by the restart time or presented as a new successful refresh.
4. Cached interval/midnight rollover works without network access. Missing
   future coverage becomes unavailable and incomplete daily statistics remain
   unavailable.
5. Corrupt/incompatible cache data and storage failures produce safe,
   actionable error reporting. Attempt remote recovery without silently
   presenting invalid cached data as valid; a working remote response can
   recover operation.
6. Persist successful schedule updates without blocking the event loop and
   remove the integration-owned cache when its config entry is removed.
   Ordinary unload/reload does not destroy valid stored coverage.

**Behavior-level evidence:** Through Home Assistant setup/entity/action
interfaces, restart from a saved schedule with upstream responses unavailable
and observe correct prices plus failed refresh health; advance the clock past
coverage expiry and midnight. Cover absent/corrupt/incompatible storage,
recovery and entry removal using the framework's public storage/test boundary,
not assertions on private cache helpers.

## Definition of done

Shared completion requirements for every story:

- Approved acceptance criteria are demonstrated by recorded evidence, not just
  an implementation claim.
- Code uses the confirmed public test seams and the available TDD skill:
  one failing behavior test, then the smallest implementation, repeated in
  vertical slices. Detailed test cases/check selectors belong in ticket
  planning, not in speculative tests written during this planning session.
- Relevant tests and existing Ruff checks pass for changed code.
  Packaging/configuration passes its relevant validators; documentation has
  source/consistency review. No test execution is required for documentation-only
  planning.
- Implementation tickets are committed to the epic integration branch, with
  relevant integrated-result verification before dependents proceed.
- Whole-epic review against these stories is recorded and actionable findings
  resolved; final relevant checks pass. The demo is documented and verified as
  far as available access permits.

## Notes

- Shared-understanding confirmation was obtained for scope and test seams;
  the complete story set and supporting planning artifacts were then approved
  on 2026-12-06. The separately presented ticket/verification plan was also
  approved on 2026-12-06; implementation has not been requested.
- Preserve the template's pinned runtime. Current online Home Assistant
  examples may use APIs introduced after that runtime.
- Proposed runtime approach: a small direct asynchronous ENTSO-E client using
  Home Assistant's shared HTTP session, not the synchronous pandas-oriented
  entsoe-py client. See the dependency trade-off in [research](research.md).
- Proposed public seams: the asynchronous ENTSO-E client and Home Assistant's
  flow/entity/action interfaces, including public diagnostic downloads if added
  to fulfill safe refresh reporting. Client tests do not prove live upstream
  availability; Home Assistant tests do not prove visual UI rendering.
- Refresh health is an explicit outcome, not a swallowed exception. The
  template coordinator's default behavior requires deliberate adaptation.
- The user explicitly requested persistence across restarts; US-07 includes
  bounded offline recovery. Validity and refresh health remain separate.
- Baseline CI failed before lint/hassfest could run; the HACS action rejected
  the private repository. Ticket planning must define local checks and
  remediation for CI checkout, without assuming green baseline checks or
  changing visibility. Public HACS validation is an accepted external delivery
  limitation.
- Research proposes hourly normal refresh, 15-minute refresh while tomorrow is
  incomplete/absent, a 30-second request timeout and at least ten minutes of
  rate-limit backoff, honoring valid longer upstream retry advice. These are
  conservative project proposals, not publication/API guarantees; the complete
  ticket/verification plan must specify and test them before implementation.
- First-party auction/classification selection is incompletely documented in
  available evidence. The proposed scope explicitly fails conflicting
  candidates instead of guessing; using a fixed selector later requires
  authoritative evidence and plan review if it changes behavior.
- No live token or definitive data-rights clearance was available. The scope
  uses per-operator direct access, local bounded storage and synthetic fixtures,
  with attribution and no bundled real-price redistribution. Operator/live
  verification remains explicitly documented, not claimed as complete.

## Approval record

- 2026-12-06: User selected Germany/Luxembourg, all listed outputs, wholesale
  prices, HACS-compatible/manual distribution and valid-cache retention.
- 2026-12-06: User confirmed Berlin delivery days and public test seams, then
  chose a cached response-returning action after its behavior was explained.
- 2026-12-06: User requested persistent schedules across restarts and accepted
  HACS packaging now with public validation/distribution awaiting an
  owner-controlled public repository.
- 2026-12-06: User selected "Approve as written; commit stories and draft
  tickets" after the complete document and research were presented. Approval
  covers US-01 through US-07 and supporting planning artifacts.
- 2026-12-06: The separate whole ticket/verification plan was approved as
  written for commitment. See [tickets](tickets.md).
- 2026-12-06: Post-migration review revision approved as a whole together with
  the ticket plan; the definition of done now says "integrated" instead of
  "merged". Story outcomes and acceptance criteria are unchanged.
- 2026-12-12: ADR 0002 (explicit SDAC/EXAA auction selection) and ADR 0003
  (refresh around the expected publication time) supersede the wording of
  US-01 AC1, US-02 AC8 and US-05 AC2 as implemented. The criteria above are kept
  as approved; see [code-review.md](code-review.md) finding S-1. The operator
  confirmed these deviations on 2026-12-12.
- Code implementation: **not requested at this planning stage**.
