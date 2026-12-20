# T-02: Surcharge list form

Status: resolved

- **ID:** T-02
- **Stories:** [US-02](../user-stories.md#us-02-manage-all-surcharges-in-one-list),
  [US-03](../user-stories.md#us-03-schedule-values-for-a-surcharge) criteria 1, 4 and 5,
  [US-04](../user-stories.md#us-04-existing-setups-keep-working) criterion 2
- **Prerequisites:** T-01

## Outcome

The options menu's four surcharge entries and the kind-specific forms are
replaced by one **Surcharges** form, as in mockups D1–D5 and
[ADR-0013](../../adr/0013-edit-all-surcharges-in-one-list-form.md). It
holds an object-selector list of surcharges, each with a nested list of
scheduled values, and saves everything with one Submit.

## Acceptance criteria

1. The options menu offers `data_sources`, `source_priority` (as today, only
   when two or more sources are selected) and `surcharges`. The steps
   `add_surcharge`, `edit_surcharge`, `remove_surcharge`, `confirm_remove`,
   `reorder_surcharges` and the three `surcharge_*` forms are removed, along
   with their translations.
2. The `surcharges` form has one field: an object selector with
   `multiple: true` and `label_field` set to the name, with no description
   field. Its default is the stored surcharges in order. Each row has:
   - name;
   - kind, a select with labelled options;
   - value, a number box without a unit;
   - absolute, a boolean;
   - schedule, a nested object selector with `multiple: true`, a date picker
     for the effective date and a value number box.
   Values are shown in ct/kWh or %, as entered today.
3. Field and option labels inside rows are static strings, taken from the
   integration's English or German translations according to the system
   language. Any other system language falls back to English.
4. The form description lists every stored surcharge in order with its kind,
   value and timeline, in entered units, e.g. "2. Network charges, fixed
   amount: 9.85 ct/kWh → from 2027-01-01: 9.12". With no surcharges, it says so.
5. A valid Submit converts entered values to stored values, stores the list
   with scheduled values sorted by date, keeps every other option, and reloads
   the entry. An empty list removes all surcharges. Submitting stored
   surcharges unchanged stores them unchanged, apart from an empty `schedule`.
6. The "absolute" flag is stored only for a percentage of the day-ahead price,
   as today.
7. Any `SurchargeError` from the submitted list is shown as an error on the
   list field. The message names the surcharge and the problem, saves nothing,
   and keeps the submitted list in the form. The translated message takes the
   surcharge's name, and where relevant the date, as placeholders.
8. The preview receives the unsaved list and shows the current price under it,
   applying values effective at the current interval's start. It shows a
   validation error instead of a price for an invalid list, and still says
   when no current price is known.
9. Scheduled values with today's or a past effective date are stored like any
   other.

## Verification

Agreed seams: the **options flow API** and the **preview websocket command**.

- `tests/test_config_flow.py`. The tests for the removed steps are replaced
  by tests for:
  - the menu options;
  - the form's default list, labels in English and German, and description;
  - stored options after Submit, including the conversion of ct/kWh and %,
    sorting, an empty list, and the unchanged round trip;
  - each error message naming its surcharge;
  - storing a past effective date;
  - labels for a language other than English and German.
- `tests/test_options_sources.py`: its menu assertions follow the new menu.
- Preview tests for an unsaved list, an invalid list and no current price.
- `tests/test_translations.py` stays green for the removed and new keys.
- The report records a manual check, in the running UI, that an error message
  shows the surcharge's name. The demo's screenshots show it again.

## Definition of done

The shared definition of done in [tasks.md](../tasks.md), plus the report
`reports/T-02-surcharge-list-form.md`.
