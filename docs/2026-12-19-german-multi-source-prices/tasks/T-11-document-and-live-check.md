# T-11: Document and live-check data sources

Status: resolved

- **ID:** T-11
- **Stories:** US-10
- **Prerequisites:** T-09, T-10

## Outcome

Operators can read where prices come from and under which terms, and every
source is shown to work against its real API.

## Acceptance criteria

1. The README describes setup with data sources, the source priority, the
   combined price, the entity set and the services. A **Data sources and
   licensing** section links each source's terms and license (CC BY 4.0 for
   SMARD and Energy-Charts) and notes that SMARD's licensing of wholesale
   prices is under review.
2. ADR-0004 is amended: each interval of the schedule attribute carries its
   data source.
3. `scripts/live-check` also checks SMARD and Energy-Charts. It reports, for
   today and tomorrow, the number of intervals, nulls and the resolution of
   each source, without printing the token or a token-bearing URL.
4. The live check has been run. The report records the date, the results for
   each source, and any difference from the recorded fixtures.

## Verification

- The README is reviewed against the stories.
- The live-check output is in the report, with the token absent.
- If ENTSO-E cannot be checked because `ENTSOE_SECURITY_TOKEN` is not set, the
  report says so and the check is marked as awaiting operator verification.

## Definition of done

See the [shared definition of done](../tasks.md#shared-definition-of-done).
