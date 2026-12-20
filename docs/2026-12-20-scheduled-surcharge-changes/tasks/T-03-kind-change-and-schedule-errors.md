# T-03: Kind-change rule and scheduled-value errors

Status: resolved

- **ID:** T-03
- **Stories:** [US-03](../user-stories.md#us-03-schedule-values-for-a-surcharge) criteria 2 and 3
- **Prerequisites:** T-02

## Outcome

The surcharge list form rejects invalid scheduled values, and a change of kind
while scheduled values exist, with messages that name the surcharge, as in
mockup D6.

## Acceptance criteria

1. Submit shows a translated message naming the surcharge for each of these:
   - a duplicate effective date, naming the date;
   - more than 10 scheduled values;
   - an invalid scheduled value;
   - a scheduled percentage out of range.
2. Submit rejects a surcharge whose kind differs from the stored surcharge of
   the same name (ignoring case) while the submitted surcharge has scheduled
   values. The message names it and asks to remove its scheduled values first.
   A kind change without scheduled values, and a renamed surcharge, are
   accepted.
3. Rejected input saves nothing and keeps the submitted list in the form.

## Verification

Agreed seam: the **options flow API**.

- `tests/test_config_flow.py`: one test per message in criterion 1, the
  rejected kind change, the accepted kind change without scheduled values, and
  the unchanged stored options after a rejection.

## Definition of done

The shared definition of done in [tasks.md](../tasks.md), plus the report
`reports/T-03-kind-change-and-schedule-errors.md`.
