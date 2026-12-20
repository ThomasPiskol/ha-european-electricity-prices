# Code review: scheduled surcharge changes

Reviewed on 2026-12-20 with the `code-review` skill, over
`git diff fb05907e29bcab312af77ed5b2f0b150453ec0ba...HEAD` (the epic's
starting commit to the merged result of T-04). Two read-only reviewers worked
in parallel: Standards (CONTRIBUTING.md, AGENTS.md, the glossary, ADRs,
`tasks.md` shared rules, ruff configuration, and the smell baseline) and Spec
([user-stories.md](user-stories.md), the task files, the spike, ADR-0013 and
the reports).

## Standards

| # | Finding | Kind | Resolution |
|---|---|---|---|
| S1 | `_error_placeholders` called `.get` on a row that is not an object, so a malformed row from a caller of the flow API raised `AttributeError` instead of a form error. | Hard (bug) | **Fixed.** The name is read only from objects. Test: `test_a_row_that_is_not_an_object_is_a_form_error`. |
| S2 | `test_translations.py` imports the private `_error_key` and asserted `len(SurchargeProblem) + 2`, coupling the test to the size of the error map. | Hard (shared rules: agreed seams) | **Fixed in part.** The size assertion is replaced by one that the two scheduled-value keys exist. The private import stays: it is the only way to prove that every problem the flow can produce has a message, and a missing translation is a user-visible defect. |
| S3 | `price_breakdown(..., at=None)` falls back to base values; every production caller passes `interval.start`, and three callers repeat the call. | Judgement | **Not changed.** T-01 requires the existing suite to stay green unchanged, and its direct calls omit `at`. The callers are covered by entity and service tests across an effective date, which fail if one forgets `interval.start`. |
| S4 | `_surcharge_to_option` re-sorts a schedule that `_schedule_from_option` already sorts. | Judgement | **Kept.** T-01 criterion 2 says writing sorts, and a `Surcharge` can be built unsorted in code. |
| S5 | `config_flow._row`/`_option` and `tariff._surcharge_to_option` map the same fields in opposite directions; a new `SurchargeProblem` touches the enum, `_ERROR_KEYS`, both translation files and the translation test. | Judgement (duplication, shotgun surgery) | **Not changed.** The two mappings differ in units (entered against stored) and in what they accept. The translation test fails when a problem lacks a message, which is the point of the repeated places. |
| S6 | Naming: the stored key and field `schedule` next to the glossary's **Price schedule**, and a bare `value` for the **Base value**. | Judgement | **Not changed.** The stored key `schedule` and the base `value` are fixed by T-01 criterion 1 and US-04 criterion 3 (downgrade keeps base values). The code and texts say "scheduled value" and "effective date". |

No other violations of ADR-0006, ADR-0007, ADR-0008, the comment rule or the
ruff rules were found.

## Spec

| # | Finding | Resolution |
|---|---|---|
| P1 | No test of the chart card with a scheduled value (US-01 criterion 5). | **Fixed.** `test_card_needs_no_regeneration_for_scheduled_values`: the generated card is identical before and after adding a scheduled value, and the horizon's per-interval `Levy` amounts are 0.07 for today and 0.02 for tomorrow, which is what the card reads. |
| P2 | No preview test with the current interval on the day before an effective date (T-02 criterion 8). | **Already covered.** `test_preview_applies_values_effective_at_the_current_interval` has the case effective tomorrow, where the current interval keeps the base value (0.2041), and the case effective today (0.2841). |
| P3 | Scope: `demo-drive schedule-surcharge`, the reflowed source-priority sentence in the README, and the `invalid_list` preview text. | **Accepted.** The first is plumbing for US-03's demo evidence, the second removes a sentence made stale by the epic, and the third is disclosed in the T-02 report. |
| P4 | `price_breakdown`'s optional `at` could hide a future caller that forgets it. | **Not changed**, see S3. |
| P5 | Same crash as S1 (T-02 criterion 7). | **Fixed**, see S1. |

Everything else matches the spec, including daylight-saving handling in
`value_at`, matching by name in the kind-change rule, and the stored format that
keeps the base `value` where it was.

## Result

`scripts/lint` leaves no changes and `python -m pytest -q` passes after the
fixes.
