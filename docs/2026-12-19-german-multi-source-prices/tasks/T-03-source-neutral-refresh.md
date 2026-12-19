# T-03: Source-neutral refresh per data source

Status: resolved

- **ID:** T-03
- **Stories:** enables US-05 to US-08
- **Prerequisites:** T-02

## Outcome

The refresh pipeline works for any data source. ENTSO-E is the first
implementation. Behavior that operators can see is unchanged.

## Acceptance criteria

1. A `DataSource` identifier (`entsoe`, `smard`, `energy_charts`) and a
   price-source interface define `async_fetch_day(zone, day) -> PriceSchedule`
   and an attribution text.
2. Errors form a source-neutral hierarchy (request, invalid data,
   authentication, communication, server, rate limit with Retry-After).
   `refresh.classify` and the coordinator use only that hierarchy. The ENTSO-E
   client raises it.
3. Each coordinator serves one data source, with its own cache, retry state and
   refresh health. Cache storage keys and retry state are per entry and source.
   The cache of the existing entry's ENTSO-E data need not be preserved.
4. Authentication failures start reauth only for the ENTSO-E source.
5. The runtime data holds the coordinators in source-priority order. Until
   T-08, the existing entities use the first coordinator.

## Seams under test

- The coordinator with a scripted price source (extend the existing
  `conftest.py` stand-in): catches error classification, backoff, Retry-After
  and cache behavior for any source. Misses HTTP decoding.
- Integration setup through `hass.config_entries`: catches wiring regressions.

## Verification

- The existing coordinator, lifecycle, refresh and sensor tests pass against
  the new interface.
- New tests: two coordinators for different sources keep separate caches and
  retry state, and only an ENTSO-E authentication failure starts reauth.

## Definition of done

See the [shared definition of done](../tasks.md#shared-definition-of-done).
