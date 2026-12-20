# Spike: one surcharge list in the options flow (variant D)

Tested on 2026-12-20 whether [variant D](mockups/mockups.md#variant-d-one-surcharge-list-home-assistant-2026123)
works in the real Home Assistant frontend. A throwaway integration in `/tmp`
showed one options form with an object-selector list of surcharges, a nested
list of scheduled values in each row, and a generic preview. It was driven
headlessly with Playwright on **Home Assistant 2026.12.3** and again on
**2026.10.4**, the current minimum. Nothing from the spike is kept except these
findings and screenshots.

## Results

| Question | 2026.12.3 | 2026.10.4 | Evidence |
|---|---|---|---|
| Object-selector list of surcharges, with add, edit, delete | ✅ | ✅ | [01](spike/01-surcharge-list.png) |
| Drag to reorder; the submitted list keeps the new order | ✅ | ✅ | [02](spike/02-after-drag-reorder.png), stored options |
| Nested list of scheduled values inside a row dialog | ✅ | ✅ | [03](spike/03-row-dialog.png), [07](spike/07-row-dialog-on-2026.10.4.png) |
| Editing a nested item, saving it, saving the row, then Submit stores the change | ✅ | ✅ | Stored options: 9.4 → 9.5 |
| Date picker and number box in the nested dialog | ✅ | ✅ | [04](spike/04-nested-scheduled-value-dialog.png) |
| Preview receives the whole list, nested values included, on every change | ✅ | ✅ | Preview payloads logged |
| Error for the whole list, shown above it | ✅ | ✅ (same API) | [06](spike/06-whole-list-error.png) |
| Conditional fields inside a row (unit or "absolute" depending on kind) | ❌ | ❌ | Core rejects `visible` in object fields: "not a valid option at 'fields.a.visible'" |
| Integration translations for nested field labels and select options | ❌ | ❌ | [05](spike/05-nested-dialog-untranslated.png): raw keys `effective_date`, `value`, `fixed` |
| Static `label` per field and labelled select options | ✅ | ✅ | [04](spike/04-nested-scheduled-value-dialog.png), [03](spike/03-row-dialog.png) |
| Row summary (`description_field`) shows a readable value | ❌ | ❌ | Shows the raw stored value, e.g. `percent_of_subtotal`, even with labelled options |

## Consequences for variant D

- **No minimum-version bump is needed.** Conditional visibility (2026.11+) was
  the reason for 2026.12.3, and it does not work inside row dialogs in any
  version. Everything that does work already works on 2026.10.4.
- **No kind-dependent fields in rows.** The value field has one fixed unit,
  so it must be unit-less, for example "Value (ct/kWh or %)", and the
  "absolute" toggle is always visible.
- **Labels in the system language.** Field labels and option labels inside
  rows are static strings, so the integration must translate them itself when
  it builds the form.
- **Plain row summaries.** A row shows its name, plus at most one stored value
  as the description, shown raw. A scheduled-value row shows "2027-01-01" and
  "9.12" without a unit.
- **Value timeline in the description.** The generic preview shows only the
  current price, with no attributes (the existing surcharge preview has the
  same limit). The timeline can only go in the form's description, built from
  the stored values when the form is shown.
- **Generic dialog titles.** Row dialogs are titled "Edit" or "Add", never
  with the surcharge's name.
- Numbers come back as JSON numbers, e.g. `9.4` rather than `9.40`, so the
  integration converts them to exact decimals as it does today.
