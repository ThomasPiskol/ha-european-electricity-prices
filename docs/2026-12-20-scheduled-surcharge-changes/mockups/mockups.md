# Scheduled surcharge changes: options-flow mockups

Four ways to let the operator enter [scheduled values](../../GLOSSARY.md) of a
surcharge in the options flow. They are static mockups, not Home Assistant:
[mockups.html](mockups.html) holds every screen, and the PNGs below are taken
from it. The example uses five surcharges. Today is 2026-12-20, and network
charges change on 2027-01-01 and again on 2027-07-01. A dashed blue outline or
a "new" tag marks what this epic adds.

Agreed for every variant: scheduled values change only the value of a surcharge.
Each takes effect at 00:00 Europe/Berlin on its effective date, and any date
is allowed, including past ones. Values stay until the operator deletes them.
Pickers label surcharges with their next change, and the live preview applies
each interval's effective value and shows the value timeline.

## Variant A: inline schedule list in the surcharge form

The menu is unchanged. The existing form of each surcharge kind gains a
collapsible **Scheduled values** section holding Home Assistant's object
selector, a list whose rows are added, edited and deleted in small dialogs.
Works with the current minimum, Home Assistant 2026.10.4.

| Step | Screen | Shows |
|---|---|---|
| 1 | [01-A1-edit-surcharge-picker.png](01-A1-edit-surcharge-picker.png) | Options → Edit surcharge; picker labels show upcoming changes |
| 2 | [02-A2-surcharge-form-with-schedule.png](02-A2-surcharge-form-with-schedule.png) | Fixed-amount form with the schedule list and the preview timeline |
| 3 | [03-A3-scheduled-value-dialog.png](03-A3-scheduled-value-dialog.png) | Row dialog: effective date picker and amount |
| 4 | [04-A4-collapsed-and-validation.png](04-A4-collapsed-and-validation.png) | Collapsed section summary; duplicate-date error |

![A2](02-A2-surcharge-form-with-schedule.png)

## Variant B: separate menu actions

The surcharge forms are unchanged. Two new menu entries schedule a value
change for a chosen surcharge or remove scheduled values across all
surcharges. To edit a scheduled value, you schedule the same date again,
which replaces it.

| Step | Screen | Shows |
|---|---|---|
| 1 | [05-B1-options-menu.png](05-B1-options-menu.png) | Menu with two new entries |
| 2 | [06-B2-pick-surcharge.png](06-B2-pick-surcharge.png) | Choose the surcharge |
| 3 | [07-B3-schedule-form.png](07-B3-schedule-form.png) | Date and value; existing schedule listed read-only; preview |
| 4 | [08-B4-remove-scheduled.png](08-B4-remove-scheduled.png) | Multi-select removal across all surcharges |

![B3](07-B3-schedule-form.png)

## Variant C: per-surcharge submenu

Choosing a surcharge under **Edit surcharge** opens a submenu for it. Its
description shows the value timeline, and its entries cover the details and
each operation on scheduled values.

| Step | Screen | Shows |
|---|---|---|
| 1 | [09-C1-surcharge-submenu.png](09-C1-surcharge-submenu.png) | Submenu with the timeline |
| 2 | [10-C2-add-scheduled-value.png](10-C2-add-scheduled-value.png) | Add a scheduled value, with preview |
| 3 | [11-C3-edit-scheduled-value.png](11-C3-edit-scheduled-value.png) | Pick a scheduled value to edit |

![C1](09-C1-surcharge-submenu.png)

## Variant D: one surcharge list (chosen; revised after the spike)

The add, edit, remove and reorder menu entries become a single **Surcharges**
form: an object-selector list of all surcharges, reordered by dragging. Each
row's dialog has the name, the kind, one value and a nested schedule list. One
Submit saves everything. The first draft expected kind-dependent fields and a
minimum of Home Assistant 2026.12.3. The [spike](../spike.md) showed that D
works on 2026.10.4, but that rows cannot have kind-dependent fields in any
version, so these screens follow what the frontend renders. The decisions
behind them are recorded in
[ADR-0013](../../adr/0013-edit-all-surcharges-in-one-list-form.md):

- Rows show the surcharge name only. The form description lists every
  surcharge with its kind, value and value timeline, from the stored values.
- The value field has no unit; its label names both units. The same applies
  in the nested scheduled-value dialog.
- The "absolute" toggle is always shown and ignored for other kinds.
- Labels inside rows are static strings in the system language.
- Problems anywhere in the list appear above it and name the surcharge.
- The kind cannot change while a surcharge has scheduled values.

| Step | Screen | Shows |
|---|---|---|
| 1 | [12-D1-options-menu.png](12-D1-options-menu.png) | Menu with one Surcharges entry |
| 2 | [13-D2-surcharge-list.png](13-D2-surcharge-list.png) | Timeline description, name-only rows, the preview's current price |
| 3 | [14-D3-surcharge-dialog.png](14-D3-surcharge-dialog.png) | Row dialog: unit-less value, absolute toggle, nested schedule |
| 4 | [15-D4-scheduled-value-dialog.png](15-D4-scheduled-value-dialog.png) | Nested dialog: date picker and value |
| 5 | [16-D5-add-surcharge.png](16-D5-add-surcharge.png) | Adding a surcharge with the kind list open |
| 6 | [17-D6-list-error.png](17-D6-list-error.png) | Error above the list for a rejected kind change |

![D2](13-D2-surcharge-list.png)

![D3](14-D3-surcharge-dialog.png)

## Comparison

| | A: inline list | B: menu actions | C: submenu | D: one list |
|---|---|---|---|---|
| Clicks to add a change (from the options menu) | 4: Edit → pick → Add → Save, Submit | 3: Schedule → pick → Submit | 4: Edit → pick → Add → Submit | 4: Surcharges → ✎ → Add → Save, Save, Submit |
| See a surcharge's whole schedule | In its form | Only in the B3 description | Submenu description | In its row dialog |
| Edit one scheduled value | ✎ in place | Re-enter the same date | Separate pick, then form | ✎ in place |
| Preview while editing the schedule | Yes | Yes | Yes | Yes, on the whole list |
| New flow steps | None | 3 | 4 | Replaces 4 menu entries with 1 form |
| Minimum Home Assistant | 2026.10.4 (unchanged) | 2026.10.4 | 2026.10.4 | 2026.10.4 (confirmed by the spike) |
| Implementation risk | Low to medium: object selector inside a section, with preview | Low: existing patterns only | Low: existing patterns only | Medium to high: rewrites the surcharge UI; nested dialogs confirmed by the spike |
| Fits the agreed rule "kind never changes" | Yes | Yes | Yes | With a rule: the kind cannot change while scheduled values exist |

## Notes

- **Row labels.** Rows in an object-selector list show the raw values of one
  label field and one description field, not computed summaries. The revised
  D screens match that; A's rows would be equally plain ("2027-01-01" and
  "9.12").
- The picker labels with the next change (A1, B2) are ordinary select-option
  labels. D has no picker; its description lists the timeline instead.
- The preview timeline drawn in A, B and C cannot be shown: Home Assistant's
  generic preview shows only the preview entity's state, without attributes.
- **Decision:** variant **D**, as revised above, chosen on 2026-12-20 over the
  recommended A. See [ADR-0013](../../adr/0013-edit-all-surcharges-in-one-list-form.md).
