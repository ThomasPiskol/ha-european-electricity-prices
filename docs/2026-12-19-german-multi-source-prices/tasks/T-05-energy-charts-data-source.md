# T-05: Energy-Charts data source

Status: resolved

- **ID:** T-05
- **Stories:** US-06
- **Prerequisites:** T-03

## Outcome

An Energy-Charts price source returns DE-LU day-ahead price schedules without
credentials.

## Acceptance criteria

1. The source requests `/price?bzn=DE-LU` for the delivery day and keeps only
   intervals within it. `unix_seconds` mark interval starts, and each interval
   ends at the next start or at the end of the resolution.
2. EUR/MWh values become price intervals in the source-neutral model. Null
   prices are gaps.
3. HTTP 429 raises the rate-limit error with Retry-After. One refresh makes at
   most one request per delivery day, which stays within 2 requests per minute.
4. Daylight-saving delivery days have 92 or 100 intervals.
5. HTTP errors, timeouts and malformed JSON raise the matching source-neutral
   errors.
6. The attribution is "Data: Energy-Charts.info (Fraunhofer ISE),
   Bundesnetzagentur | SMARD.de, CC BY 4.0".

## Seams under test

- `async_fetch_day` with `aioclient_mock` and recorded Energy-Charts responses:
  catches decoding, gap, rate-limit and error handling. Misses the live API's
  current shape, which T-11 checks.

## Verification

- Recorded fixtures for a complete day, a daylight-saving day, a response with
  nulls, 429 with Retry-After, 500 and malformed data.

## Definition of done

See the [shared definition of done](../tasks.md#shared-definition-of-done).
