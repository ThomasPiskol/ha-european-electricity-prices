# T-04: SMARD data source

Status: resolved

- **ID:** T-04
- **Stories:** US-05
- **Prerequisites:** T-03

## Outcome

A SMARD price source returns DE-LU day-ahead price schedules without
credentials.

## Acceptance criteria

1. The source reads `index_quarterhour.json` for filter 4169 and region DE-LU.
   It then reads the weekly file or files that cover the requested delivery
   day, using millisecond timestamps.
2. EUR/MWh values become 15-minute price intervals in the source-neutral model.
3. Null values are gaps. A day with some nulls is a partial schedule, and a day
   with only nulls is missing, so both are polled again.
4. Daylight-saving delivery days have 92 or 100 intervals.
5. HTTP errors, timeouts, malformed JSON and a missing index entry raise the
   matching source-neutral errors.
6. The attribution is "Data: Bundesnetzagentur | SMARD.de, CC BY 4.0".

## Seams under test

- `async_fetch_day` with `aioclient_mock` and recorded SMARD responses: catches
  decoding, gap and error handling. Misses the live API's current shape, which
  T-11 checks.

## Verification

- Recorded fixtures (index and weekly files) for a complete day, a day with
  nulls, a delivery day spanning two weekly files, a daylight-saving day, and
  HTTP 404, 500 and malformed responses.

## Definition of done

See the [shared definition of done](../tasks.md#shared-definition-of-done).
