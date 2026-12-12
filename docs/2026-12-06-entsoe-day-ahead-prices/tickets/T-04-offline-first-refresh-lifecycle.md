# T-04 - Make refresh and storage offline-first

Status: resolved
Epic: `entsoe-day-ahead-prices`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-05 refresh/recovery; US-07; validity ADR.
**Prerequisites:** T-03.
**Outcome:** Known valid prices survive transient fetch failures and offline
restarts while refresh/storage problems remain explicit.
**Kind:** code.

## Acceptance criteria

1. Use a versioned Home Assistant `Store` cache, bounded to relevant current/
   next delivery days, with zone/units/coverage/last-success metadata but no
   token or raw bodies. Persist updates asynchronously; remove on entry removal,
   not ordinary unload.
2. Validate restored identity/schema/intervals, discard expired coverage, and
   attempt upstream recovery after invalid storage. Initialization/restoration
   never counts as a newly successful refresh.
3. Current price stays usable during transient failure only while covered.
   Expose refresh health through a refresh-status enum sensor (`ok`/`pending`/
   `error`) with a safe `error_category` attribute, and a last-successful-refresh
   timestamp sensor restored from the cache, using the shared vocabulary in
   [tickets.md](../tickets.md). No diagnostics download in this epic. Storage
   failures are reported separately from successful HTTP retrieval; do not
   claim persistence succeeded. The coordinator fetches each delivery day
   separately: a failure for one day does not discard another day's validated
   result, and the successful day is stored. After authentication or
   rate-limit errors, the remaining day is not requested in the same refresh.
   Last successful refresh advances only when every requested day returns
   `complete`, `partial` or `no_data`; health is `error` if any day failed.
4. Normal refresh is hourly; refresh every 15 minutes while tomorrow is absent/
   partial, independent of a fixed publication hour. Use a 30-second request
   timeout. No overlapping refreshes or sensor-specific polling.
5. On 429, wait at least ten minutes and honor valid longer Retry-After advice.
   For transient network/server failures use bounded exponential backoff
   starting at one minute, capped at one hour, with jitter; scheduled/manual
   refresh cannot bypass active rate-limit backoff. Invalid, ambiguous or
   rejected responses use the normal hourly schedule, not the 15-minute
   incomplete-tomorrow cadence or exponential retry; health shows `error` with
   that category until a real fetch succeeds.
6. Valid no-data remains a publication outcome; unclassified rejection is an
   error. Authentication triggers reauthentication and stops unauthorized
   retry loops. Recovery resets failure health only after a real successful
   fetch; known coverage remains bounded by its delivery times.
7. Midnight and interval expiry work offline; all refresh/storage/timer cleanup
   is correct on unload/removal.

## TDD behaviors and concrete evidence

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
- Today valid plus tomorrow ambiguous: today's current price updates and is
  stored, tomorrow keeps its previous cached state, refresh status is `error`
  with `ambiguous_data`, and last successful refresh does not advance.
- Ordinary unload/reload retains usable storage; entry removal deletes only its
  own cache and pending callbacks.

Run
`python -m pytest -q tests/test_lifecycle.py tests/test_refresh.py tests/test_sensor.py`
plus Ruff. Repeat on the integrated result; include client tests if error/client
contracts change.

**Expected files:** coordinator, storage/runtime/lifecycle, health reporting,
English text, `tests/test_refresh.py` and focused lifecycle tests.
