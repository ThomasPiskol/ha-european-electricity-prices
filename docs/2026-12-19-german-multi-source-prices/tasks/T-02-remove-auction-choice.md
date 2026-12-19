# T-02: Remove the auction choice

Status: resolved

- **ID:** T-02
- **Stories:** US-02
- **Prerequisites:** T-01

## Outcome

The integration uses only the SDAC day-ahead auction, as decided in
[ADR-0010](../../adr/0010-sdac-only.md).

## Acceptance criteria

1. The options menu has no **Auction** entry, and setup has no auction choice.
   Its translations are removed.
2. ENTSO-E requests ask only for the SDAC sequence. A returned series with
   another sequence is rejected as invalid.
3. Refresh timing uses only the SDAC expected publication time (13:00 Berlin).
4. A stored `auction` option on an existing entry is ignored.
5. Code paths that exist only for EXAA, such as the `Auction` enum and
   auction-keyed prefetch and verified data, are removed or simplified.

## Seams under test

- Config and options flow through Home Assistant's flow API: catches a
  leftover auction step or menu entry. Misses client internals.
- `EntsoePriceClient.async_fetch_day` with recorded responses: catches a
  non-SDAC series being accepted.
- `refresh.next_refresh` and `days_to_request`: catch publication-time
  regressions.

## Verification

- Tests for EXAA behavior are removed or turned into SDAC-only tests.
- A price-client test rejects an EXAA series in an SDAC request.

## Definition of done

See the [shared definition of done](../tasks.md#shared-definition-of-done).
