# T-04: README for the surcharge list and scheduled values

Status: resolved

- **ID:** T-04
- **Stories:** [US-05](../user-stories.md#us-05-operators-can-learn-how-to-schedule-a-change)
- **Prerequisites:** T-03

## Outcome

The README describes the Surcharges form and scheduled values, replacing the
description of the old surcharge menu entries.

## Acceptance criteria

1. The options section and **Surcharges and the dynamic tariff** describe:
   - the Surcharges menu entry;
   - the list, with dragging to reorder;
   - the row dialog and its unit-less value;
   - the "absolute" toggle and the kinds it applies to;
   - deleting a row without confirmation, undone by closing without Submit;
   - the description's timeline;
   - the preview.
2. A scheduled-values subsection explains:
   - effective dates at 00:00 Europe/Berlin;
   - that the value in effect at each interval's start applies;
   - using 0 to introduce or abolish a surcharge;
   - past dates;
   - that superseded values are kept;
   - the limit of 10 per surcharge;
   - the kind-change rule.
3. No text describes the removed menu entries or kind-specific forms.

## Verification

Non-test checks: the README's links resolve, and a reader can follow it
alongside the demo. There are no code changes.

## Definition of done

The shared definition of done in [tasks.md](../tasks.md), plus the report
`reports/T-04-readme.md`.
