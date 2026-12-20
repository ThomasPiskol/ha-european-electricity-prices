# Scheduled surcharge changes

Status: **Approved as a whole set on 2026-12-20.** Test seams agreed: tariff
calculation, entities and service, options flow API, preview websocket command.
Epic ID: `scheduled-surcharge-changes`.
Epic branch: `epic/scheduled-surcharge-changes`, starting commit
`fb05907e29bcab312af77ed5b2f0b150453ec0ba`.

## Problem statement

As a Home Assistant operator, I know in advance when one of my surcharges
changes, for example a levy that changes by law on 2027-01-01. Today I must
remember to edit the surcharge on that day, and until I do, the prices are
wrong. Prices published the afternoon before the change are also wrong,
because the new value already applies to them. I want to enter the new value
ahead of time, with its effective date, so the dynamic tariff switches by
itself at the start of that day. I also want to manage my surcharges and their
scheduled values in one place.

Use the [project vocabulary](../GLOSSARY.md), in particular **Surcharge**,
**Scheduled value**, **Effective date**, **Price breakdown** and **Dynamic
tariff**. Design inputs:

- the [mockups](mockups/mockups.md), of which variant D, as revised, was
  chosen;
- the [spike](spike.md);
- [ADR-0013](../adr/0013-edit-all-surcharges-in-one-list-form.md).

[ADR-0006](../adr/0006-price-entities-in-eur-per-kwh.md),
[ADR-0007](../adr/0007-price-entities-report-the-dynamic-tariff.md) and
[ADR-0008](../adr/0008-entity-ids-follow-system-language.md) still apply. The
existing behavior described in the [README](../../README.md) and the
[dynamic tariff epic](../2026-12-13-dynamic-tariff/user-stories.md) is
unchanged unless a story says otherwise.

## Out of scope

- Changing a surcharge's name, kind, "absolute" flag or position on a date.
  Only its value can be scheduled.
- Validity windows for surcharges. A surcharge introduced or abolished on a
  date gets a scheduled value of 0 before or after that date.
- Effective times other than the start of a delivery day, and time zones other
  than Europe/Berlin.
- Removing superseded scheduled values automatically.
- New entities or attributes that announce upcoming changes.
- A new minimum Home Assistant version or a config-entry migration.
- Config subentries.
- Translations other than English and German.

## Shared acceptance requirements

- **Effective value.** A surcharge's value for a price interval is the value of
  its latest scheduled value whose effective date starts at or before the
  interval's start. The effective date starts at 00:00 Europe/Berlin. Before
  the first effective date, the surcharge uses its base value. Everything else
  in the calculation is unchanged: order, kinds, exactness and rounding.
- **Scheduled values.** A surcharge holds at most 10 scheduled values. Their
  effective dates are unique within that surcharge, and any date is allowed,
  including today and past dates. A value follows the same rules as the base
  value of its kind: ct/kWh for a fixed amount, which may be negative, and %
  from -100 to 1000 for a percentage. Scheduled values stay until the operator
  deletes them.
- **Translations.** Every new or changed text is in English and German.
  Labels inside list rows use the system language.
- **Compatibility.** Options stored before this epic remain valid unchanged,
  and an entry without scheduled values behaves exactly as before.

## User stories

### US-01: The tariff switches on the effective date

**Outcome:** Every price the integration reports uses, for each price
interval, the surcharge values in effect at that interval's start.

**Acceptance criteria:**

1. With a scheduled value effective tomorrow, today's intervals use the base
   value and tomorrow's intervals use the scheduled value. This holds for the
   price breakdown, the current and next price, the daily statistics, the price
   horizon schedule and the price-schedule service response.
2. The switch happens at 00:00 Europe/Berlin, including on daylight-saving
   transition days. The next price crosses the boundary correctly.
3. With several scheduled values, each interval uses the latest one effective
   at its start. A scheduled value with a past effective date applies to all
   intervals from that date onwards.
4. A scheduled value of 0 removes that surcharge's amount from the dynamic
   tariff, and the price breakdown shows 0 for it.
5. The chart card shows, for each interval, the surcharge amounts of the
   values in effect then, without being regenerated.

**Acceptance evidence:** Tests at the tariff calculation seam, which take a
price interval and surcharges with scheduled values and return the price
breakdown. Integration tests of the entities and the service with a frozen
clock across an effective date, including a daylight-saving day.

### US-02: Manage all surcharges in one list

**Outcome:** The options menu has one **Surcharges** entry. It opens a single
form that lists all surcharges, where the operator adds, edits, deletes and
reorders them and saves everything with one Submit. This is variant D in the
[mockups](mockups/mockups.md).

**Acceptance criteria:**

1. The options menu offers Data sources, Source priority and Surcharges. The
   add, edit, remove and reorder surcharge entries and the kind-specific forms
   are gone.
2. The form lists the stored surcharges in order, each row showing its name.
   Rows are reordered by dragging, edited in a dialog with name, kind, value,
   the "absolute" toggle and scheduled values, added with **Add** and deleted
   with the delete icon without a confirmation step. Closing the form without
   Submit changes nothing.
3. The form description lists every stored surcharge in order with its kind,
   value and value timeline, for example "2. Network charges, fixed amount:
   9.85 ct/kWh → from 2027-01-01: 9.12".
4. The value field has no unit; its label names ct/kWh for a fixed amount and %
   for a percentage. The "absolute" toggle is ignored for kinds other than a
   percentage of the day-ahead price.
5. Submit validates the whole list under the existing rules: names present and
   unique ignoring case, at most 20 surcharges, percentages in range. A problem
   is shown above the list, names the surcharge it concerns, and saves nothing.
6. A valid Submit stores the list and reloads the entry, and the entities report
   the new dynamic tariff.
7. While the form is open, the preview shows the current price under the
   unsaved list, or that no current price is known.
8. An entry with no surcharges shows an empty list with **Add**, and saving an
   empty list removes all surcharges.

**Acceptance evidence:** Options-flow tests through Home Assistant's flow API:
menu options, the form's default list and description, the stored options
after Submit, and errors. A test of the preview websocket command. Demo
screenshots of the list, the row dialog and an error.

### US-03: Schedule values for a surcharge

**Outcome:** In a surcharge's row dialog, the operator adds, edits and deletes
scheduled values, each with an effective date and a value.

**Acceptance criteria:**

1. The row dialog has a **Scheduled values** list. Each row shows its
   effective date and value and opens a dialog with a date picker and the
   value.
2. Submit rejects, naming the surcharge: two scheduled values with the same
   effective date, more than 10 scheduled values, or a value outside its
   kind's range.
3. Submit rejects a change of kind while the surcharge has scheduled values,
   naming the surcharge and asking to remove them first. With no scheduled
   values, the kind can change.
4. Scheduled values are stored with their surcharge in effective-date order,
   whatever order they were entered in, and the form shows them in that order
   next time.
5. Today's and past effective dates are accepted, and superseded scheduled
   values remain until deleted.

**Acceptance evidence:** Options-flow tests: storing scheduled values, each
rejection, and the order after storing. A demo step that schedules a value
for tomorrow and shows it in tomorrow's intervals.

### US-04: Existing setups keep working

**Outcome:** Upgrading needs no action, and downgrading keeps the base values.

**Acceptance criteria:**

1. Surcharge options stored before this epic load unchanged, and the prices
   reported after the upgrade equal those reported before it.
2. Opening and submitting the new form without changes keeps the stored
   surcharges equal to before, apart from an empty list of scheduled values.
3. Each surcharge still stores its base value where it was stored before, so
   a version without this epic reads the base values and ignores the
   scheduled values.

**Acceptance evidence:** Tests that set up an entry with options in the
pre-epic format and compare the entity states and the stored options after a
round trip through the form.

### US-05: Operators can learn how to schedule a change

**Outcome:** The README explains the surcharge list and scheduled values.

**Acceptance criteria:**

1. The README's surcharge section describes the Surcharges form, the row
   dialog, scheduled values with their effective date at 00:00 Europe/Berlin,
   the value 0 for introducing or abolishing a surcharge, and the kind-change
   rule.
2. Screenshots or descriptions of the old menu entries are replaced.

**Acceptance evidence:** The README review in the final code review, and the
demo following the README.

## Notes

- The preview shows only the current price. A scheduled value whose effective
  date lies in the future does not change the preview. The description's
  timeline and, after Submit, the price horizon schedule show it.
- US-01 does not depend on the new form. It can be built and tested with
  stored options before US-02 and US-03 exist.
- The list form drops the kind-specific helper texts of the old forms. The
  description and README carry that guidance instead.
