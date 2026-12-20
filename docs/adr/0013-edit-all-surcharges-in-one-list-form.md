# Edit all surcharges in one list form

Status: accepted on 2026-12-20.

The options flow edits every surcharge in one form, **Surcharges**. It holds an
object-selector list: drag a row to reorder, open it to edit, and add or delete
rows. Each row's dialog has the name, the kind, one value, the "absolute"
toggle and a nested list of scheduled values. One Submit validates and saves
the whole list. This replaces the separate add, edit, remove and reorder menu
entries and the kind-specific forms. The aim is one place to manage a
surcharge and its scheduled values, without one menu round trip per
operation.

The list has limits, confirmed by the
[spike](../2026-12-20-scheduled-surcharge-changes/spike.md) on Home Assistant
2026.10.4 and 2026.12.3. These explain why the form looks plainer than the
kind-specific forms it replaces:

- Fields inside a row cannot depend on the kind. So the value field has no
  unit; its label names both ct/kWh and %. The "absolute" toggle is always
  shown and is ignored for kinds other than a percentage of the day-ahead
  price.
- Integration translations do not reach labels inside rows. They are static
  strings in the system language, as entity IDs are
  ([ADR-0008](0008-entity-ids-follow-system-language.md)).
- A row shows only raw stored values, so rows show the surcharge name alone.
  The form description lists every surcharge with its kind, value and value
  timeline, built from the stored values.
- Errors can attach only to the whole list, so each message names the
  surcharge it concerns.
- The kind cannot change while a surcharge has scheduled values, because its
  values would silently change meaning between ct/kWh and %.

No new minimum Home Assistant version is needed.

## Considered options

- **Inline schedule list in each kind-specific form** (variant A in the
  [mockups](../2026-12-20-scheduled-surcharge-changes/mockups/mockups.md)).
  It has lower risk and keeps units per kind, but keeps four menu entries and
  one pick step per surcharge.
- **Separate menu actions or a per-surcharge submenu** (variants B and C).
  These use only existing patterns, but spread one surcharge over several
  screens.
- **A config subentry per surcharge.** Rejected because subentries have no
  user-controlled order, and surcharge order changes the tariff.
