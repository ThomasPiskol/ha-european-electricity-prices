# T-04 report: README for the surcharge list and scheduled values

## Changes

`README.md` only; no code.

- Feature list: surcharges are managed in one list, with scheduled values.
- **Change data sources and their priority**: the menu offers its entries
  before **Surcharges**; the source priority no longer refers to reordering
  surcharges.
- **The three kinds of surcharge**: points to scheduled values.
- **Manage surcharges** is rewritten for the Surcharges form: the Surcharges
  menu entry; the description's timeline; the list, with dragging to reorder,
  the row dialog, deleting without confirmation (nothing is stored before
  Submit, so closing the form undoes it) and Add; the unit-less value and the
  "absolute" switch and the kind it applies to; Submit's validation, including
  an empty list; the preview; labels in the system language; the reload.
- New **Scheduled values** subsection: effective dates at 00:00 Europe/Berlin;
  the value in effect at each interval's start and the prices it covers; up to
  10 per surcharge in date order; past and today's dates; superseded values are
  kept; 0 to introduce or abolish a surcharge; the percentage range; the
  kind-change rule with matching by name; the preview's limit.
- Troubleshooting: the damaged-options and preview rows refer to the list.
- The old menu entries (add, edit, remove, reorder) are no longer described.

## Verification

- Every in-page link of the README resolves to a heading (checked with a
  script).
- The README was followed against the running form: menu, description, rows,
  row dialog, error above the list. The demo repeats it with screenshots.
- `scripts/lint` and `python -m pytest -q` are unaffected by this task.

## Deviations and open points

None.
