# T-03 - Configure the real integration and show its first price

Status: resolved
Epic: `entsoe-day-ahead-prices`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-01; US-03 current price and lifecycle; US-06 domain identity.
**Prerequisites:** T-02.
**Outcome:** An operator can configure Grid Price and see a correctly timed
current wholesale price through the real Home Assistant lifecycle.
**Kind:** code; coherent template conversion.

## Acceptance criteria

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
7. Live response check (operator-run, non-test evidence): with the operator's
   own token, run one read-only fetch for today and tomorrow, plus one request
   with a deliberately invalid token. Record in the T-03 report only a shape
   summary (curve type, resolution, series and point counts, schedule status)
   and the invalid-token HTTP status and acknowledgment reason code. Record no
   prices, token or raw body. If curve/resolution semantics contradict the
   client's assumptions (for example, omitted positions labelled A01, or
   overlapping PT15M/PT60M series), or an invalid token does not return
   HTTP 401/403, pause and revise the plan before T-04.
   Implement it as `scripts/live-check` (not a pytest test) reading the token
   from `ENTSOE_SECURITY_TOKEN`; an unset or empty value exits non-zero with a
   clear message. Follow CONTRIBUTING.md, "Development secrets".

## TDD behaviors and concrete evidence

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
Repeat relevant checks on the integrated result.

**Expected files:** integration conversion, flow/setup/current sensor/English
text, configuration logger reference, focused Home Assistant tests.
