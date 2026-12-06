# T-02 - Add an asynchronous ENTSO-E price client

Status: resolved
Epic: `entsoe-day-ahead-prices`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-02; shared numeric/time/security requirements.
**Prerequisites:** T-01.
**Outcome:** One public client call returns validated native-interval schedules
or explicit categorized errors from ENTSO-E.
**Kind:** code.

## Acceptance criteria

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

## TDD behaviors and concrete evidence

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
