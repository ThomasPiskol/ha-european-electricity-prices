# T-02 report: Surcharge list form

## Changes

- Options menu (`config_flow.py`): `data_sources`, `source_priority` (only with
  two or more sources) and `surcharges`. The steps `add_surcharge`,
  `edit_surcharge`, `remove_surcharge`, `confirm_remove`, `reorder_surcharges`
  and the three `surcharge_*` forms are gone, with the "too many surcharges"
  abort and their translations.
- The `surcharges` step has one field: an `ObjectSelector` (`multiple`,
  `label_field` = `name`, no `description_field`) with the fields `name`,
  `kind` (dropdown with labelled options), `value` (box, no unit),
  `absolute` and `schedule`. `schedule` is a nested `ObjectSelector` with
  `effective_date` (date picker, label field) and `value` (box, description
  field). Name, kind, value, effective date and scheduled value are required.
  The default is the stored list in ct/kWh or %. The step declares the
  preview.
- Row labels are static strings, as the spike found: `_async_row_texts` reads
  them from the integration's own translations (`options.step.surcharges.data`
  and `selector.surcharge_kind`) in German for a German system language, and in
  English for every other language.
- Description: `{surcharges}` lists every stored surcharge with kind, value in
  entered units and each scheduled value, for example
  `1. Network charges, fixed amount: 9.85 ct/kWh → from 2027-01-01: 9.12`.
  Names are escaped for Markdown. An empty list says so.
- Submit (`surcharges_with`): converts entered ct/kWh and % to exact stored
  decimals, validates the whole list with `surcharges_from_options`, writes it
  through `surcharges_to_options` (scheduled values sorted, `schedule` only when
  not empty, `absolute` only for a percentage of the day-ahead price), keeps
  every other option, and reloads through `OptionsFlowWithReload`. An empty list
  removes all surcharges. A value that is not a finite number is passed on so
  that the validation reports it with its surcharge.
- Errors: a `SurchargeError` becomes an error on the `surcharges` field, saves
  nothing and keeps the submitted list as the form's default. The message takes
  the placeholders `name` (or `#position` for an empty name), `position`,
  `date`, `max_surcharges` and `max_scheduled_values`. `SurchargeError` gained
  `effective_date` so that the message can name the date of a scheduled value.
  Messages exist for every `SurchargeProblem`, so the problems of scheduled
  values (T-03's list) already have wording here; T-03 adds the kind-change
  rule and its tests.
- Preview (`preview.py`): receives the unsaved list and prices the current
  interval with the values in effect at its start. An invalid list gives the
  general error `invalid_list` instead of a price, because the frontend fills
  an error with the placeholders of the form's last description, which cannot
  name the surcharge of a preview. Submit names it. No current price still says
  so. The "waits for a value" case is gone with the per-row forms.
- `scripts/demo-drive`: `add-surcharge` and a new `schedule-surcharge` use the
  list form.

## Tests

- `tests/test_config_flow.py`: tests of the removed steps replaced by tests of
  the menu; the default list in entered units; the form's structure (one
  object-selector list, label field, nested schedule); labels in English,
  German and French (falls back to English); the description, with Markdown
  escaping and the empty case in German; stored options after Submit (ct/kWh
  and % conversion, sorting, other options kept, absolute only for its kind,
  order); an empty list; the unchanged round trip of pre-epic options; a past
  effective date; the errors empty name, duplicate name, invalid value,
  percentage out of range (both ends) and too many surcharges, each with the
  surcharge's name or position, the form's list, and nothing saved; the message
  filled with its placeholders; a real reload without any ENTSO-E request; a
  schedule-only change reloading the entry (closing T-01's open point); the
  preview of an unsaved list (worked example 0.267274), of values effective
  today and tomorrow, of an empty list, with the combined schedule, of invalid
  lists, and without a current price in English and German.
- `tests/test_options_sources.py`: menu assertions follow the new menu.
- `tests/test_translations.py`: every error key the flow can produce has a
  message in both languages, as have the row labels, the summary phrases and
  the kind labels.
- Expected values are worked by hand in the tests.

## Commands

- `scripts/lint`: no changes, all checks passed.
- `python -m pytest -q`: 453 passed.

## Manual check in the running UI

Home Assistant 2026.10.4 with a disposable config, synthetic prices and five
surcharges set through `scripts/demo-drive add-surcharge` and
`schedule-surcharge`, which use the new form through the REST API. In the
browser: **Configure → Surcharges** shows the description, the rows and the
preview's current price (0.410157 EUR/kWh). **Add** opens a dialog with name,
kind, value, the absolute switch and the scheduled values. Adding a surcharge
"network charges" and pressing **Submit** shows the error "network charges:
another surcharge already has this name." above the list, which still contains
the new row, and the preview's general error. Closing without Submit changed
nothing.

## Deviations and open points

- The preview error is general ("The list is not valid yet. Submit it to see
  what to fix.") rather than naming the surcharge, for the frontend reason
  above. The acceptance criterion asks only for "a validation error".
- The row summary of the form description uses the kind phrases "fixed amount",
  "% of day-ahead price" and "% of subtotal"; the "absolute" flag is not shown
  in it.
- The UI check of an error message is repeated for the demo, with screenshots.
