# Dynamic tariff

Status: **Approved as a whole set on 2026-12-13.**
Epic ID: `dynamic-tariff`.
Integration branch: `epic/dynamic-tariff`, starting commit
`9430a14e275139a2b47166599d0cf456ea27e7c7`.

## Problem statement

As a Home Assistant operator using European Electricity Prices, I want the
prices the integration reports to be what I actually pay per kWh, not just
the day-ahead price. My supplier adds network charges, levies, its own markup
and VAT. I want to enter these charges in the UI as easily as possible, in the
units printed on my bill. I also want a chart that shows how each interval's
price is made up.

Use the [project vocabulary](../GLOSSARY.md), in particular **Surcharge**,
**Surcharge amount**, **Price breakdown** and **Dynamic tariff**.
[ADR 0007](../adr/0007-price-entities-report-the-dynamic-tariff.md) records
that every reported price becomes the dynamic tariff and amends
[ADR 0004](../adr/0004-expose-price-schedule-on-price-horizon-sensor.md).
[ADR 0006](../adr/0006-price-entities-in-eur-per-kwh.md) (EUR/kWh) still
applies. The design inputs are in [research.md](research.md). The existing
behavior described in the [README](../../README.md) is unchanged unless a
story says otherwise.

## Out of scope

- Time-of-use surcharges and surcharges from other entities, such as a
  Schedule helper, sensor states or forecast attributes. See the research
  addendum.
- Presets for countries or suppliers.
- VAT-inclusive (gross) surcharge values, and clamping or flooring of negative
  prices.
- Monthly or yearly standing charges, credits and support schemes.
- Comparing consumption costs under a dynamic tariff versus a fixed tariff.
- Other bidding zones and currencies.
- Charts that update their series automatically when surcharges change, for
  example via the `auto-entities` card or one entity per surcharge.
- Changing the security token outside the existing reauth flow.
- Translations other than English and German.

## Shared acceptance requirements

- **Surcharge kinds.** A surcharge is one of three kinds:
  - **Fixed amount**: entered in ct/kWh, may be negative.
  - **Percentage of the day-ahead price**: entered in %, with an option to
    apply it to the absolute day-ahead price.
  - **Percentage of the subtotal**: entered in %, used for VAT.
- **Calculation.** For each price interval:
  - The subtotal starts at the day-ahead price.
  - Surcharges apply in their configured order, each one to the running
    subtotal.
  - A surcharge's amount is the subtotal after it minus the subtotal before it.
  - The dynamic tariff is the final subtotal.
  - The calculation is exact. Nothing is clamped, and amounts are signed.
- **Reported values.** Every reported price and surcharge amount is in EUR/kWh
  and rounded to 6 decimal places. Only reported values are rounded.
- **No surcharges.** With no surcharges configured, every reported price
  equals the day-ahead price exactly as before this epic, and the
  `surcharges` mapping is empty.
- **Data sources.** Computing or recomputing prices never contacts ENTSO-E.
  The cache keeps only day-ahead prices.
- **Units in the UI.** Every form field shows its unit: ct/kWh for amounts and
  % for percentages.
- **Translations.** Every user-facing string exists in English and German.
- **Token safety.** No token value or token-bearing URL appears in code, docs,
  logs or demo output.

## Stories

### US-01 Manage surcharges

As an operator, I can add, edit, remove and reorder surcharges in the
integration's options, so that my tariff matches my bill.

Acceptance criteria:

1. *Configure* opens a menu with these entries: **Auction**, **Add
   surcharge**, **Edit surcharge**, **Remove surcharge** and **Reorder
   surcharges**. Entries that need an existing surcharge are hidden or refuse
   when none exist.
2. **Add surcharge** asks for the kind first. It then shows a form for that
   kind only:
   - a name;
   - a value in ct/kWh or %;
   - for "percentage of the day-ahead price" only, the absolute-value option.

   The new surcharge is appended to the end of the list.
3. **Edit surcharge** lets the operator pick a surcharge and change its name,
   value and option. Its kind cannot be changed.
4. **Remove surcharge** removes one or more selected surcharges after
   confirmation.
5. **Reorder surcharges** moves a selected surcharge to a chosen position.
6. Validation rejects each of the following, with a specific error on the
   affected field:
   - an empty name;
   - a name that duplicates another case-insensitively;
   - a non-finite value;
   - a percentage outside −100 % to +1000 %;
   - a 21st surcharge.
7. Completing any surcharge action saves the options and reloads the entry
   without contacting ENTSO-E.
8. **Auction** keeps today's behavior, including the ENTSO-E check. It does
   not change the surcharges, and surcharge actions do not change the
   auction.

Suggested evidence: options-flow tests driving each menu path through
`hass.config_entries.options`. They assert the stored options, the validation
errors, and that the ENTSO-E client is not called for surcharge actions.

### US-02 Prices report the dynamic tariff

As an operator, I see my dynamic tariff on the current, next and daily
minimum, maximum and average price sensors, so that automations and the
Energy dashboard use the price I pay.

Acceptance criteria:

1. The current, next and daily statistic sensors report the dynamic tariff
   calculated as in the shared requirements. The daily average is weighted by
   interval duration, as before.
2. A percentage of the day-ahead price keeps the day-ahead price's sign
   unless its absolute-value option is set. With the option set, it uses the
   absolute day-ahead price.
3. A worked example with a negative day-ahead price gives a negative
   percentage-of-subtotal amount, and the amounts still sum to the dynamic
   tariff.
4. After the surcharges change, all cached intervals, including earlier
   intervals of today, are recalculated on reload. Recorded history is not
   changed.
5. Existing entity IDs, English names, units and the availability rules are
   unchanged.

Suggested evidence:
- sensor tests with a frozen clock and known-good worked examples, covering
  the fixed and both percentage kinds, the absolute-value option, a negative
  day-ahead price, ordering effects, rounding and no surcharges;
- a reload test showing the recalculation without an ENTSO-E call.

### US-03 Price breakdown

As an operator, I can read the price breakdown for every interval, so that I
can chart or check it.

Acceptance criteria:

1. Each record in the `prices` attribute and in the `get_prices` response has:
   - `price`: the dynamic tariff;
   - `day_ahead_price`;
   - `surcharges`: a mapping of each surcharge's name to its amount, in
     configured order.

   `start` and `end` are unchanged.
2. The current price sensor has the attributes `day_ahead_price` and
   `surcharges` for its interval. They are absent when there is no current
   interval.
3. The `prices` attribute stays excluded from the recorder. The current
   price sensor's new attributes are recorded only if their size allows.
4. Within the 6-decimal rounding, `day_ahead_price` plus the surcharge amounts
   equals `price` in every record.

Suggested evidence: sensor and service tests asserting the record shape
against worked examples, with no surcharges and with three surcharges, plus
the unrecorded-attribute check.

### US-04 Preview while editing

As an operator, I can see the effect of the surcharge I am adding or editing
before I save it.

Acceptance criteria:

1. While filling in the add and edit forms, the dialog shows the current
   dynamic tariff calculated with the values entered so far. It also shows the
   current day-ahead price and the resulting price breakdown.
2. Invalid input shows the validation error instead of a preview.
3. When no current interval is cached, the preview says so instead of showing
   a price.
4. If Home Assistant's generic flow preview cannot render for this
   integration, the form description shows the same worked example based on
   the saved surcharges, and the deviation is recorded in the ticket report.

Suggested evidence: a websocket test of the preview subscription with valid,
invalid and no-current-interval input, and the epic demo with a screenshot of
the preview.

### US-05 Stacked chart of the price breakdown

As an operator, I can paste the example card and see each interval's
day-ahead price and its surcharges stacked, with the dynamic tariff on top.

Acceptance criteria:

1. `examples/apexcharts-price-chart.yaml` is a stacked chart with these series:
   - a "Day-ahead price" column, which keeps the different color for negative
     values;
   - an "All surcharges" column showing the sum of the surcharge amounts;
   - a "Dynamic tariff" line.

   All three are in ct/kWh over 48 hours, with the "now" marker and the
   current price in the header.
2. With no surcharges configured, the card still renders. The "All surcharges"
   column is zero and the line matches the day-ahead price columns.
3. The README embeds the same YAML. It states the minimum apexcharts-card
   version that stacks correctly, and shows the pattern for one column per
   named surcharge.
4. The existing automated check still passes:
   - the README embeds the file verbatim;
   - the file is valid YAML;
   - only default entity IDs are used.

Suggested evidence: `tests/test_example_card.py`, and the epic demo showing
the card with surcharges, a negative day-ahead price and no surcharges.

### US-06 Generated detailed chart card

As an operator, I can get a ready-to-paste card with one column per
configured surcharge, without writing YAML myself.

Acceptance criteria:

1. A new action, `european_electricity_prices.get_chart_card`, takes a
   `config_entry_id` and returns apexcharts-card YAML as a string.
2. The card follows the example card's style. It has:
   - the day-ahead price column first;
   - one stacked column per surcharge in configured order, named after the
     surcharge;
   - the dynamic tariff line;

   all in ct/kWh.
3. The card uses the entry's current entity IDs from the entity registry, so
   renamed entities work.
4. With no surcharges, the card contains only the day-ahead price column and
   the dynamic tariff line.
5. Surcharge names containing quotes or other YAML or JavaScript special
   characters produce valid YAML and a working data generator.
6. An unknown or unloaded entry raises a translated error.
7. The action is documented in the README and in `services.yaml`.

Suggested evidence: service tests that parse the returned YAML. They check
the series order, names and entity IDs, renamed entities, special-character
names and no surcharges. The epic demo pastes a generated card.

### US-07 German translation

As a German-speaking operator, I can use the whole integration in German.

Acceptance criteria:

1. `translations/de.json` translates every string in `translations/en.json`,
   including setup, reauth, options, selectors, services and exceptions.
2. An automated check fails when the two files differ in their set of keys or
   placeholders.
3. The German texts use the domain terms consistently, for example Aufschlag,
   Day-Ahead-Preis and dynamischer Tarif. The ticket records the term choices.
4. Entity names are translated. English names stay as they are today. New
   installations follow Home Assistant's entity ID language rules, and
   existing entity IDs are unchanged (ADR 0008).

Suggested evidence: the key-parity test, and review of the German text.

### US-08 Documentation

As an operator, I can understand what the integration's prices mean and how
to configure my surcharges.

Acceptance criteria:

1. The README explains:
   - surcharges, their kinds and the calculation order;
   - that values are entered net of VAT, with VAT as a percentage of the
     subtotal added last;
   - the behavior with negative day-ahead prices;
   - that reported prices are the dynamic tariff.
2. The README includes a clearly labelled illustrative German example
   (network charges, Stromsteuer 2.05 ct/kWh, VAT 19 %). It tells operators
   to take their values from their own bill.
3. The README's statements that the integration reports only wholesale prices
   and does not handle supplier tariffs are updated. The entity table,
   attribute and action descriptions match US-02, US-03 and US-06.
4. The Energy dashboard guidance says the current price sensor now includes
   surcharges.
5. The README says that entity IDs follow the system language when the
   entities are first created, and shows the English entity IDs.

Suggested evidence: README review against these criteria, and the
example-card sync test.

## Notes

- The example card currently has a header-only current price series of type
  `line`. With `stacked: true`, lines stack with other lines, so that series
  must not be added to the dynamic tariff line. The ticket needs to verify
  this in the demo. A possible fix is to give the header series its own Y
  axis.
- An apexcharts-card `name` is static text, which is why US-06 exists.
- The final epic demo runs Home Assistant in the devcontainer with offline
  cached prices, including a negative interval. Live steps need
  `ENTSOE_SECURITY_TOKEN`.

## Approval record

- **2026-12-13:** the operator approved the whole story set.
- **2026-12-13, revision:** the operator approved translating entity names
  (new criteria US-07 AC4 and US-08 AC5, reworded US-02 AC5, ADR 0008).
- **apexcharts-card version** (open question resolved as proposed): the README
  states v2.3.0 or later, because earlier versions stack line series
  incorrectly. The demo runs on v3.0.0, the current HACS release.
  **Revised on 2026-12-13 by the operator:** v3.0.0 is the minimum, now that it
  is released. The demo runs on v3.0.0.
