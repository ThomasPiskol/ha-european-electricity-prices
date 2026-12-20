# T-03 report: Kind-change rule and scheduled-value errors

## Changes

- `tariff.py`: `check_kind_changes(stored, submitted)` and the problem
  `KIND_CHANGED_WITH_SCHEDULE`. A submitted surcharge that has scheduled
  values and whose name, ignoring case, matches a stored surcharge of another
  kind is rejected, with the index of the submitted row. A renamed surcharge
  counts as a new one, and deleting and recreating one under the same name in
  one Submit counts as a kind change, as decided in `tasks.md`.
- `config_flow.py`: `surcharges_with` applies the rule after the list is
  validated, so Submit and the preview refuse the same lists. The new message
  key is `kind_changed_with_schedule`.
- Translations (English and German): "{name}: the kind cannot change while it
  has scheduled values. Remove them first."
- The wording of the scheduled-value problems (duplicate effective date, more
  than 10, invalid value, percentage out of range) was written in T-02,
  together with the error mapping, because every `SurchargeError` needed a
  message. T-03 adds the tests that pin each message.

## Tests

`tests/test_config_flow.py`, through the options flow API:

- one test per scheduled-value message, comparing the English text filled with
  the placeholders: duplicate effective date (naming the date), 11 scheduled
  values (naming the surcharge), a non-finite scheduled value (naming the
  date), and a scheduled percentage above 1000 % and below -100 %. Each leaves
  the stored options unchanged and keeps the submitted list in the form;
- exactly 10 scheduled values are accepted;
- the kind change is rejected for a changed name case and for delete and
  recreate under the same name, with the stored options unchanged and the list
  kept, and the message read in full;
- the accepted cases: a kind change without scheduled values, and a renamed
  surcharge with a changed kind and scheduled values;
- the preview refuses a list with a rejected kind change.

## Commands

- `scripts/lint`: no changes, all checks passed.
- `python -m pytest -q`: 465 passed.

## Deviations and open points

None.
