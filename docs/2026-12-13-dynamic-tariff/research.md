# User-defined price formula and price breakdown chart: research report

## Executive Summary

Make the price formula an ordered list of named price lines, entered in the options flow, not a free-text formula. Use an `ObjectSelector` with `multiple: true` and `fields` (HA 2025.7+), which gives an add/edit/reorder list editor with no custom frontend[^1][^2]. Each line has a kind and a value:
- a fixed amount per kWh,
- a percentage of the day-ahead price,
- a time-of-use amount,
- VAT as a percentage of the running subtotal.

This one structure covers every European tariff surveyed (DE, NL, AT, DK, SE, NO, BE)[^3].

Because the lines are applied in order, each line's contribution is simply `subtotal_after − subtotal_before`. So the breakdown is exact by construction, and the segments always sum to the total, even with negative prices.

Existing integrations confirm the trade-off:
- Jinja-template approaches are powerful but hard to use and give no breakdown: ENTSO-e (`JaccoR/hass-entso-e`), Nordpool and energidataservice (`MTrab/energidataservice`)[^4][^5][^6].
- Fixed numeric fields are easy but cannot model time-of-use grid fees: EPEX Spot (`mampfes/ha_epex_spot`)[^7].
- Users of energidataservice explicitly ask for a per-component breakdown to plot[^8].

For the chart, expose one list of `{start, end, <line>: value…, total}` records, on an unrecorded attribute and/or a `get_prices` action. apexcharts-card v3.0.0 (released 2026-12-13) stacks columns with columns and lines with lines. You can therefore draw the breakdown as stacked columns with a single `total` line on top[^9][^10].

---

## 1. Starting point in this repository

| Aspect | Current state |
|---|---|
| Price unit | ENTSO-E EUR/MWh is converted exactly to EUR/kWh `Decimal` in `price_client._price()`[^11] |
| Model | `PriceInterval(start, end, price)` in UTC, inside a `PriceSchedule`[^12] |
| Chart data | The price-horizon sensor has a `prices` attribute holding `{start, end, price}`. It is in `_unrecorded_attributes` because it is about 17 KB (ADR-0004)[^13] |
| Action | `get_prices(config_entry_id, day)` returns the same `interval_data` records[^14] |
| Options flow | `OptionsFlowWithReload` with the auction only. It currently replaces the whole options dict[^15] |
| Domain language | The glossary already defines **Surcharge** and **Dynamic tariff** (day-ahead price plus surcharges). It says to avoid "grid price" and unqualified "fee"[^16] |
| Constraints | ADR-0006 says all price entities use EUR/kWh, and ct/kWh is presentation only[^17]. The example card is checked by `tests/test_example_card.py`[^18] |

**Natural seam.** Apply the price lines between the cached wholesale `PriceInterval.price` and the float conversions in `sensor.py` and `price_stats.interval_data`[^19]. Keep the cache wholesale-only, so changing options never invalidates cached data.

```mermaid
flowchart LR
  A[ENTSO-E XML<br/>EUR/MWh] --> B[price_client<br/>EUR/kWh Decimal]
  B --> C[(price_cache<br/>wholesale only)]
  C --> D[price_stats]
  O[Options: ordered price lines] --> T[tariff calculator<br/>pure function]
  D --> T
  T --> S1[Dynamic tariff sensors<br/>state = total]
  T --> S2[breakdown list<br/>unrecorded attribute]
  T --> S3[get_prices action<br/>response with components]
  S2 --> X[apexcharts-card<br/>stacked columns + total line]
  S3 --> X
```

---

## 2. How others let users enter surcharges

| Integration | Entry method | Order of application | Time of use | Breakdown exposed |
|---|---|---|---|---|
| ENTSO-e (`hass-entso-e`) | `TemplateSelector` Jinja template using `current_price`. The template's result replaces the price, then VAT is applied as a separate fraction field[^4] | template, then × (1 + VAT) | yes, `now()` is faked to each price slot | no, final price only |
| Nordpool | plain `str` template `additional_costs`, added to the spot price[^5] | VAT on the spot price only, then + template | yes, via `now()` | `additional_costs_current_hour` only |
| energidataservice | automatically fetched DK grid tariffs plus a `cost_template`[^6] | (spot + template + tariffs) × (1 + VAT) | yes, hourly from DataHub | tariff attribute; full breakdown requested in #938/#998[^8] |
| EPEX Spot (`ha_epex_spot`) | three float fields: % surcharge, absolute surcharge, tax %[^7] | `(p + abs(p)·pct + abs_surcharge) · (1 + tax)` | **no** (issue #211, §14a)[^20] | separate market-price and total sensors |
| Dynamic Energy Contract Calculator | many per-unit and per-day fields plus supplier presets[^21] | (base + markup + tax) · (1 + VAT) | no | totals |
| BE electricity prices (`renaudallard`) | built-in model | VAT folded into each component | – | `PriceBreakdown{energy, network, taxes, all_in}`[^22] |

**Lessons, with evidence:**
- **Template syntax is hard for users.**
  - Nordpool's own README example `{{ current_price * 0.19 + 0.023 | float}}` has an operator-precedence trap.
  - Nordpool settings could not be edited after setup (#102).
  - Templates that use `states()` break the sensor (#356).
  - UI settings were silently not applied (#461)[^5].
  - ENTSO-e shows a single generic "invalid template" error, and its README example puts VAT inside the template next to a separate VAT field, so users can count VAT twice[^4].
- **The order of operations differs between integrations and must be documented.** Nordpool applies VAT to the spot price only, while energidataservice applies it to everything[^5][^6].
- **Percentages on negative prices matter.** EPEX Spot switched to `abs(price)` after issue #34[^7]. aWATTar AT charges 3 % of the absolute spot price, while Belgian suppliers use a plain `a × Belpex + b`, which changes sign with the price[^3]. So both behaviours are needed.
- **Time-of-use grid fees are required.** Examples are DK peak 17–21 with summer and winter rates, DE §14a Module 3 with NT/ST/HT windows, and NO day versus night[^3]. Fixed fields alone fail here (EPEX #211)[^20].

---

## 3. What a dynamic tariff is made of, by country

The skeleton is the same everywhere[^3]:

`day-ahead price → supplier markup (absolute and/or %) → grid tariff (flat or time-of-use) → per-kWh taxes and levies → VAT on everything`

| Country | Typical lines (per kWh) | Time-of-use? | VAT |
|---|---|---|---|
| DE | supplier markup, network charges, Stromsteuer 2.05 ct, Konzessionsabgabe (1.32–2.39 ct), KWKG 0.446 ct, Offshore 0.941 ct, §19 surcharge 1.559 ct | §14a Module 3 (NT/ST/HT, set by each operator) | 19 % on everything |
| NL | purchase fee, energy tax €0.09161 net | no | 21 % |
| AT | aWATTar 3 % of \|spot\| (older tariff: +1.5 ct), regional grid fees | regional | 20 % |
| DK | net tariff, transmission tariff, system tariff, elafgift | yes, hourly and seasonal | 25 % on everything incl. tax |
| SE | markup, grid fee, energiskatt 36.0 öre net | some network operators | 25 % |
| NO | markup, nettleie (day/night), with elavgift and Enova included | yes | 25 % (not in the north) |
| BE | `1.02 × Belpex + 0.49 c€` (sign-preserving %), grid, levies | not verified | 6 % |

Fixed monthly fees (Grundpreis, abonnement), yearly credits (NL tax reduction) and NO support schemes do **not** belong in a per-kWh formula[^3]. Some values are quoted including VAT (NL energy tax, SE energiskatt), so the UI should either take net values or offer an "includes VAT" flag per line[^3]. The 2026 rates above come from secondary sources, so verify them before shipping them as presets.

---

## 4. Making formula entry as easy as possible

### 4.1 Recommended model: ordered price lines

Each line is `{name, kind, value, unit, options}`. The day-ahead price is the implicit first line.

| `kind` | Computation on the running subtotal | Covers |
|---|---|---|
| `per_kwh` | `+ value` (converted from ct/kWh or EUR/kWh) | taxes, levies, flat grid fee, fixed markup |
| `percent_of_price` | `+ value% × price`, with an option to use `abs(price)` | aWATTar 3 %, Belgian 1.02×, EPEX % surcharge |
| `time_of_use` | `+ value` from the first matching rule `{from, to, weekdays?, months?}`, otherwise a default value | DK tariffs, §14a, NO day/night |
| `percent_of_subtotal` | `+ value% × subtotal` | VAT (normally the last line) |

Your example `(spot + 0.12 + 0.0205) × 1.19` becomes:
1. `Network charges`, per_kwh, 12 ct
2. `Electricity tax`, per_kwh, 2.05 ct
3. `VAT`, percent_of_subtotal, 19 %

Evaluation is plain Python arithmetic on `Decimal`. That means no `eval`, no new dependency, and it is trivial to unit-test. For time-of-use rules, match on the interval start in the bidding-zone timezone (Europe/Berlin), not UTC, because the repo stores UTC timestamps and defines delivery days in Berlin time[^11].

### 4.2 UI building blocks (all native to HA, no custom frontend)

| Need | HA feature | Available since |
|---|---|---|
| Add, edit, reorder and delete lines | `ObjectSelector(multiple=True, fields=…, label_field="name", description_field="kind")`. It renders a sortable list with drag handles, pencil and delete icons, and an add dialog built from `fields`[^2] | 2025.7. Field `default` since 2026.10[^1] |
| Value entry | `NumberSelector(step="any", mode=BOX, unit_of_measurement=…)` so values like 0.0205 are accepted[^23] | 2022.10 |
| Line type and unit | `SelectSelector` with `translation_key` | long-standing |
| Optional advanced settings | `section(..., {"collapsed": True})`[^24] | 2024.7 |
| Live preview of the computed price | `async_show_form(preview="european_electricity_prices")` plus a static `async_setup_preview` that registers `european_electricity_prices/start_preview`. The frontend uses `flow-preview-generic` for **any** domain except `template` and `generic_camera`. It sends `{flow_id, flow_type, user_input}` (debounced, 250 ms) and renders the `{state, attributes, error}` events it receives[^25][^26] | works for config and options flows[^27] |
| Alternative: one subentry per line | `ConfigSubentryFlow` with add and reconfigure. Translations go under `config_subentries.<type>`[^28] | 2025.3[^1] |

The repo pins `homeassistant==2026.10.4`[^18], so everything above is available.

A real core example of `ObjectSelector` with `fields` and `multiple` inside a config flow is the Compensation integration[^29]:

```python
CONF_DATAPOINTS: ObjectSelector(
    ObjectSelectorConfig(
        label_field="uncompensated_value",
        description_field="compensated_value",
        multiple=True,
        translation_key=CONF_DATAPOINTS,
        fields={
            CONF_UNCOMPENSATED_VALUE: ObjectSelectorField(
                required=True, selector=NumberSelector(...)
            ),
            CONF_COMPENSATED_VALUE: ObjectSelectorField(
                required=True, selector=NumberSelector(...)
            ),
        },
    )
)
```

A sketch for this integration (not tested):

```python
PRICE_LINES_SELECTOR = ObjectSelector(
    ObjectSelectorConfig(
        multiple=True,
        label_field="name",
        description_field="kind",
        translation_key="price_lines",
        fields={
            "name": ObjectSelectorField(required=True, selector=TextSelector()),
            "kind": ObjectSelectorField(
                required=True,
                selector=SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            "per_kwh",
                            "percent_of_price",
                            "time_of_use",
                            "percent_of_subtotal",
                        ],
                        translation_key="price_line_kind",
                    )
                ),
            ),
            "value": ObjectSelectorField(
                required=True,
                selector=NumberSelector(
                    NumberSelectorConfig(mode=NumberSelectorMode.BOX, step="any")
                ),
            ),
            "unit": ObjectSelectorField(
                selector=SelectSelector(
                    SelectSelectorConfig(
                        options=["ct_per_kwh", "eur_per_kwh", "percent"]
                    )
                )
            ),
        },
    )
)
```

**Time-of-use rules.** A flat object field cannot hold a nested list of rules. There are two ways around this:
- (a) Use one line per time window, each with `from`/`to` `TimeSelector` fields plus a `weekdays` multi-select. Lines whose window doesn't match an interval contribute 0. This keeps the whole UI to one list.
- (b) Use a separate options step, or a subentry type, for schedules.

Option (a) is simplest for users and fits §14a (three windows) and DK (three or four windows per season).

### 4.3 Ease-of-use features ranked by value

1. **Presets.** A dropdown such as "Germany (typical 2026)", "Netherlands", "Denmark – Radius" or "Empty" pre-fills the line list, and the user only edits the values. Prior art: Dynamic Energy Contract Calculator presets, EPEX Spot German defaults (3 %, 0.1193 €, 19 %), and Solar Monkey country defaults[^7][^21][^30].
2. **Units users already know.** Let users enter ct/kWh and %, and store canonical EUR/kWh and fractions. ENTSO-e asks for "0.21 for 21 %", and EPEX Spot had to migrate an absolute surcharge from ct to EUR, both of which show how error-prone this is[^4][^7].
3. **A worked example right in the form.** The generic preview can show the current interval as "Day-ahead 0.084 → … → Total 0.312 EUR/kWh", with the per-line amounts as attributes[^25]. A cheaper fallback is a confirm step that uses `description_placeholders`.
4. **Specific validation errors.** For example: "VAT must be the last line", "percent value out of range", "duplicate line name". Avoid one generic "invalid formula" error.
5. **Optional expert expression (deferred).** If it's ever needed, add one `expression` line kind evaluated by a whitelisted `ast` evaluator of about 30 lines, or `simpleeval==1.0.8` (MIT, no dependencies), with variables `price` and `subtotal`. It appears as one segment[^31]. HA's Jinja `Template.async_render` also works, but it runs in the event loop per slot. A formula like `(spot + 0.12) * 1.19` contains no `{{ }}`, so HA treats it as static text unless you wrap it[^31].

---

## 5. Turning the formula into chart segments

### 5.1 Decomposition rule

For each interval, start with `subtotal = price` (segment `day_ahead`). For each line in order, compute `new = apply(line, subtotal)`, set `segment[line.name] = new − subtotal`, then `subtotal = new`. Finally `total = subtotal`.

- **The sum is exact.** Σ segments = total, with no allocation error. Round only for presentation.
- **VAT stays visible as its own segment.** This matches an invoice. The alternative is the Belgian integration's model, which folds VAT into each component[^22], or Frank Energie's per-component tax fields[^32]. One VAT segment is easier to understand and is what the ordered model gives naturally.
- **Negative prices.** With a negative day-ahead price and a negative subtotal, the VAT segment is negative too, and the stack still sums to the total. ApexCharts stacks negative values downward from 0, separately from the positive values[^33]. The bars therefore show "taxes above, negative price below", and the total line marks the net result.

### 5.2 Data shape

Use one record per interval, with fixed keys for the chart and dynamic keys for the user's lines:

```json
{
  "start": "2026-12-13T23:00:00+00:00",
  "end":   "2026-12-13T23:15:00+00:00",
  "price": 0.0841,
  "components": {"Network charges": 0.12, "Electricity tax": 0.0205, "VAT": 0.0427},
  "total": 0.2673
}
```

- A single list keeps the timestamps identical for every series, which stacking requires[^9].
- **Size.** The existing `prices` list (192 × `{start, end, price}`) is already about 17 KB and therefore unrecorded[^13]. Adding components roughly doubles or triples that. Keep the new list out of the recorder: either put it on the same unrecorded attribute or on a new unrecorded attribute. The card reads the live state either way[^9]. Rounding to 5–6 decimals keeps the size down.
- **Action alternative.** Extend `get_prices` with `components` and `total` per interval, following Frank Energie's `get_prices` pattern[^32]. apexcharts-card can call the action from `data_generator` via `hass.connection.sendMessagePromise({type: 'call_service', …, return_response: true})`, but the Tibber example re-polls every 5–15 s, so set a longer `update_interval`[^9].
- **Contract.** ADR-0004 and ADR-0006 treat entity IDs and the `prices` shape as a user contract and require EUR/kWh[^13][^17]. Adding new keys or a new attribute, plus new Dynamic tariff entities, avoids breaking existing cards. This decision deserves a new ADR.

### 5.3 apexcharts-card configuration

These `stacked` rules apply in v2.3.0 and later, and v3.0.0 is the current stable release:
- "Each series type stacks on its own: columns with columns, areas with areas and lines with lines."
- "Values only stack when they share the same timestamp."
- "When you mix types, the Y axis is sized for the sum of all the series: set the Y axis `max`…"[^10]

Before PR #1137, lines ignored `stacked`. Either way a single `total` line is not added on top of the columns[^34].

```yaml
type: custom:apexcharts-card
stacked: true
graph_span: 48h
span: {start: day}
now: {show: true, label: Now}
yaxis:
  - id: price
    decimals: 1
    min: '|-1|'      # soft bound so negative prices are not clipped
series:
  - entity: sensor.european_electricity_prices_price_horizon
    name: Day-ahead
    type: column
    yaxis_id: price
    unit: ct/kWh
    data_generator: |
      return (entity.attributes.prices || []).map(p => [new Date(p.start).getTime(), p.price * 100]);
  - entity: sensor.european_electricity_prices_price_horizon
    name: Network charges
    type: column
    yaxis_id: price
    unit: ct/kWh
    data_generator: |
      return (entity.attributes.prices || []).map(p => [new Date(p.start).getTime(), (p.components?.["Network charges"] ?? 0) * 100]);
  # … one column series per line (Electricity tax, VAT, …)
  - entity: sensor.european_electricity_prices_price_horizon
    name: Total
    type: line
    curve: stepline
    stroke_width: 2
    color: black
    yaxis_id: price
    unit: ct/kWh
    data_generator: |
      return (entity.attributes.prices || []).map(p => [new Date(p.start).getTime(), p.total * 100]);
```

Notes:
- **Line names are user-defined.** One series per line has to be written by hand. Document a template, or ship the generated YAML in the docs or the diagnostics output.
- **Unit conversion.** `transform` is documented for history data and probably doesn't apply to `data_generator` output, so do the ×100 to ct/kWh inside the generator[^35].
- **Tooltip.** The v3.0.0 modern tooltip lists every series. `modern_tooltip.custom` receives `rows` and `points` and can render a sum[^35].
- **Colours.** Per-point `{x, y, fillColor}` objects let you colour negative day-ahead bars differently[^35].
- **Keep the axis sane.** The Y axis is sized for the sum of all series, so set `max` if the total line makes it too tall[^10].

---

## 6. Suggested next steps

1. Write an ADR for "Dynamic tariff via ordered price lines". It should record:
   - the line kinds and the order of application,
   - a single VAT segment,
   - the `abs()` option for percentages,
   - time-of-use matched in bidding-zone local time,
   - new entities versus changing existing ones,
   - breakdown exposure (attribute and/or action).
2. Add `tariff.py` as a pure function `(interval, lines) → (segments, total)`, test-first with negative-price and time-of-use cases.
3. Extend the options flow with the `ObjectSelector` list plus a preset dropdown. Merge into the existing options so the auction isn't lost[^15].
4. Add the generic preview websocket (`<domain>/start_preview`) for the worked example.
5. Add `components` and `total` to the chart data and the action, and add a second example card with stacked columns. Keep the README embedding in sync with the example test[^18].

---

## Confidence Assessment

**High confidence:**
- The repo structure and seams. These come from a direct read of HEAD `9430a14e`.
- How the peer integrations work (code read at pinned SHAs).
- HA selector, section, subentry and preview mechanics. These were read from core `90965000` and frontend `86873a92` source, and the versions were checked against release notes and PR merge dates.
- apexcharts-card v3.0.0 `stacked` semantics. These come from the docs and the changelog at the release tag.

**Medium confidence:**
- Stacking of negative values in ApexCharts. This was read from `Helpers.js` source comments and an issue, and was not rendered.
- The custom-domain generic preview. The frontend code shows any domain maps to `flow-preview-generic`, but no custom integration was tested.
- Whether `transform` and `invert` apply to `data_generator` output. This is not documented, so the advice is to do conversions in the generator.
- Breakdown attribute size estimates.

**Lower confidence / assumptions:**
- 2026 tax and levy values per country come from secondary sources and must be re-verified before they become presets. Finland and the AT and BE grid-fee structures were not verified.
- The Tibber field list (`energy`, `tax`, `total`) was confirmed only via the docs.rs mirror.
- The UX ranking and the "one VAT segment" choice are design recommendations, not established standards.
- I assumed the feature stays DE-LU-first. Currency conversion for DK, SE and NO was out of scope, because the repo only supports DE-LU in EUR[^11].

The GitHub code-search index did not cover these public repos, so the SHAs cited are repository HEADs fetched via the GitHub API or raw content.

---

## Footnotes

[^1]: Config subentries: core PR #136121, merged 2025-02-10, HA 2025.3 (developers blog `2025-02-16-config-subentries.md`). ObjectSelector `fields`/`multiple`: core PR #147215, merged 2025-06-24, HA 2025.7 release notes. Field `default`: PR #179810, HA 2026.10.
[^2]: [home-assistant/frontend `src/components/ha-selector/ha-selector-object.ts`](https://github.com/home-assistant/frontend/blob/86873a925ccd9571cd229b510269aa813e86aa40/src/components/ha-selector/ha-selector-object.ts): `ha-sortable` list, `_reorderable`, `_renderItem` with `label_field`/`description_field`, `_addItem`/`_editItem` via `showFormDialog`.
[^3]: Tariff structure sources: hausenergiekompass.com/de/strompreis-zusammensetzung (DE 2026), s-w-w.com 2026 levy explanation PDF, energiemarie.de §14a Modul 3, energieprijsvandaag.nl and evergroen.nl (NL 2026), awattar.at/tariffs/hourly and the aWATTar tariff sheet PDF (AT), skattebetalerne.dk and dinelpris.dk (DK), selectra.se and elkostnaden.se (SE), gebyr.net (NO), and the Energie.be November dynamic tariff card plus orku.be (BE). All via web search snippets.
[^4]: [JaccoR/hass-entso-e @ cbdf67ac](https://github.com/JaccoR/hass-entso-e/tree/cbdf67ac0e73fd685a02e27ad7b6bef2c5af7ca6): `custom_components/entsoe/const.py:12-32`, `config_flow.py:163-250` (TemplateSelector, `current_price=0` test render, `missing_current_price`), `coordinator.py:56-110` (render per slot with faked `now()`, then `* (1 + vat)`), `README.md:52-57`.
[^5]: [custom-components/nordpool @ 1eaa2490](https://github.com/custom-components/nordpool/tree/1eaa2490943bb41a2e322e9349ba2d7c6746a94b): `custom_components/nordpool/config_flow.py:54-90`, `sensor.py:253-300` (VAT on spot only, template added), `sensor.py:391-392`. Issues #102, #213, #356, #461.
[^6]: [MTrab/energidataservice @ a6174d0e](https://github.com/MTrab/energidataservice/tree/a6174d0ecd8f35a4f3ba7ad329b0e0c1aef40a03): `custom_components/energidataservice/const.py:44-64`, `tariffs/energidataservice/__init__.py:64-196`, `sensor.py:886-975` (`_calculate`: `(price + template + tariff) * (1 + vat)`).
[^7]: [mampfes/ha_epex_spot @ 72fb547c](https://github.com/mampfes/ha_epex_spot/tree/72fb547cdb4cc8bbcf65862c54815fcfd67782db): `custom_components/epex_spot/const.py:32-45`, `config_flow.py:171-190`, `SourceShell.py:185-204` (`to_total_price` with `abs()`), `__init__.py:205-209` (ct→EUR migration), `README.md:117-120`. Issues #34, #108, #218.
[^8]: [MTrab/energidataservice#938](https://github.com/MTrab/energidataservice/issues/938) requests `price_breakdown_today: [{hour, spot, tariffs, …, total}]`; linked PR #998.
[^9]: [RomRider/apexcharts-card @ 60032b8b](https://github.com/RomRider/apexcharts-card/tree/60032b8bf990dd3d32e8efb54b4abfb69968afe3): `docs/source/advanced/data-generator.md`, `docs/source/config/series.md`. Recorder 16 KB message quoted in apexcharts-card issue #825. Tibber `sendMessagePromise` example: community.home-assistant.io/t/tibber-prices-with-apex-charts-using-service-tibber-get-prices/809404.
[^10]: [apexcharts-card `docs/source/config/main.md:28` @ v3.0.0](https://github.com/RomRider/apexcharts-card/blob/60032b8bf990dd3d32e8efb54b4abfb69968afe3/docs/source/config/main.md#L28). v3.0.0 was released 2026-12-13 (GitHub releases API).
[^11]: [custom_components/european_electricity_prices/price_client.py:36-38,106-138,202,342-387](https://github.com/ThomasPiskol/ha-european-electricity-prices/blob/9430a14e275139a2b47166599d0cf456ea27e7c7/custom_components/european_electricity_prices/price_client.py#L106-L138)
[^12]: [custom_components/european_electricity_prices/price_models.py:39-83](https://github.com/ThomasPiskol/ha-european-electricity-prices/blob/9430a14e275139a2b47166599d0cf456ea27e7c7/custom_components/european_electricity_prices/price_models.py#L39-L83)
[^13]: [custom_components/european_electricity_prices/sensor.py:178-199](https://github.com/ThomasPiskol/ha-european-electricity-prices/blob/9430a14e275139a2b47166599d0cf456ea27e7c7/custom_components/european_electricity_prices/sensor.py#L178-L199) and `docs/adr/0004-*` (the `prices` attribute on the horizon sensor).
[^14]: [custom_components/european_electricity_prices/services.py:32-116](https://github.com/ThomasPiskol/ha-european-electricity-prices/blob/9430a14e275139a2b47166599d0cf456ea27e7c7/custom_components/european_electricity_prices/services.py#L32-L116)
[^15]: [custom_components/european_electricity_prices/config_flow.py:184-218](https://github.com/ThomasPiskol/ha-european-electricity-prices/blob/9430a14e275139a2b47166599d0cf456ea27e7c7/custom_components/european_electricity_prices/config_flow.py#L184-L218)
[^16]: [docs/GLOSSARY.md](https://github.com/ThomasPiskol/ha-european-electricity-prices/blob/9430a14e275139a2b47166599d0cf456ea27e7c7/docs/GLOSSARY.md): Surcharge, Dynamic tariff, Fixed tariff.
[^17]: [docs/adr/0006-price-entities-in-eur-per-kwh.md](https://github.com/ThomasPiskol/ha-european-electricity-prices/blob/9430a14e275139a2b47166599d0cf456ea27e7c7/docs/adr/0006-price-entities-in-eur-per-kwh.md)
[^18]: `tests/test_example_card.py` and `examples/apexcharts-price-chart.yaml` at `9430a14e`. Test deps: `homeassistant==2026.10.4`, `pytest-homeassistant-custom-component==0.13.375`.
[^19]: `sensor.py:130,150,175` and `price_stats.py:76-82,100-117` at `9430a14e`.
[^20]: mampfes/ha_epex_spot issue #211 (variable §14a EnWG grid charges cannot be modelled).
[^21]: [bvweerd/dynamic_energy_contract_calculator @ 7a254bca](https://github.com/bvweerd/dynamic_energy_contract_calculator/blob/7a254bca9991239da8233c4b636282f1716b3473/README.md), README lines 172-265.
[^22]: renaudallard/homeassistant_be_electricity_prices `pricing.py:73-81, 566-585` and `docs/pricing-model.md` (main branch, SHA not captured).
[^23]: [home-assistant/core `homeassistant/helpers/selector.py:1495-1560`](https://github.com/home-assistant/core/blob/90965000d71f655ebe5c3338da39760627fd3aac/homeassistant/helpers/selector.py#L1495-L1560). `step: any` via core PR #78265 (2022.10).
[^24]: [home-assistant/core `homeassistant/data_entry_flow.py:1004-1030`](https://github.com/home-assistant/core/blob/90965000d71f655ebe5c3338da39760627fd3aac/homeassistant/data_entry_flow.py#L1004-L1030). Introduced in PR #118369 (2024.7).
[^25]: [home-assistant/frontend `src/data/preview.ts`](https://github.com/home-assistant/frontend/blob/86873a925ccd9571cd229b510269aa813e86aa40/src/data/preview.ts) (`HAS_CUSTOM_PREVIEW`, `previewModule`, `subscribePreviewGeneric`) and `src/dialogs/config-flow/previews/flow-preview-generic.ts`.
[^26]: [home-assistant/frontend `src/dialogs/config-flow/step-flow-form.ts:150-166`](https://github.com/home-assistant/frontend/blob/86873a925ccd9571cd229b510269aa813e86aa40/src/dialogs/config-flow/step-flow-form.ts#L150-L166)
[^27]: [home-assistant/core `homeassistant/data_entry_flow.py:572-574,634-640,980-981`](https://github.com/home-assistant/core/blob/90965000d71f655ebe5c3338da39760627fd3aac/homeassistant/data_entry_flow.py#L572-L574); [`config_entries.py:4542-4550`](https://github.com/home-assistant/core/blob/90965000d71f655ebe5c3338da39760627fd3aac/homeassistant/config_entries.py#L4542-L4550) (options-flow preview). Example: [`components/statistics/config_flow.py:149-228`](https://github.com/home-assistant/core/blob/90965000d71f655ebe5c3338da39760627fd3aac/homeassistant/components/statistics/config_flow.py#L149-L228).
[^28]: [home-assistant/core `homeassistant/components/openai_conversation/strings.json`](https://github.com/home-assistant/core/blob/90965000d71f655ebe5c3338da39760627fd3aac/homeassistant/components/openai_conversation/strings.json) (`config_subentries.<type>.entry_type/initiate_flow/step`); `config_entries.py:4223-4366`.
[^29]: [home-assistant/core `homeassistant/components/compensation/config_flow.py:68-96`](https://github.com/home-assistant/core/blob/90965000d71f655ebe5c3338da39760627fd3aac/homeassistant/components/compensation/config_flow.py#L68-L96)
[^30]: help.solarmonkey.nl/en/articles/15202591-dynamic-contract-calculations (NL/DE default values); jpawlowski.github.io/hass.tibber_prices/user/community-examples.
[^31]: [home-assistant/core `homeassistant/helpers/template/__init__.py:432-505`](https://github.com/home-assistant/core/blob/90965000d71f655ebe5c3338da39760627fd3aac/homeassistant/helpers/template/__init__.py#L432-L505) (`is_static`, `ensure_valid`, `async_render`). simpleeval 1.0.8 and asteval 1.0.10 on PyPI.
[^32]: indyjonesnl.github.io/frank-energie-price-history/api (`marketPrice`, `marketPriceTax`, `sourcingMarkupPrice`, `energyTaxPrice`); archofthings/home-assistant-frank-energie README (`get_prices` response fields).
[^33]: [apexcharts/apexcharts.js `src/charts/common/bar/Helpers.js:620-678` @ 5d130010](https://github.com/apexcharts/apexcharts.js/blob/5d13001098943a8141b5d2d30272756fd6722529/src/charts/common/bar/Helpers.js#L620-L678) ("Negatives stack away from the axis in series order"); issue apexcharts/apexcharts.js#4814.
[^34]: RomRider/apexcharts-card PR #1137, merged as `fed1ec07af706f7350bd000e05344cda97b9f5a8` (2026-12-08); `CHANGELOG.md:719,755` @ v3.0.0.
[^35]: apexcharts-card `docs/source/config/series.md` (lines 10-22, 171-174), `docs/source/config/tooltip.md`, and `CHANGELOG.md` (modern tooltip) @ `60032b8b`.

---

## Addendum: time-of-use values from other entities

This addendum follows up the research in conversation on 2026-12-13.

A sensor's state is a single value that is valid now. It cannot price future intervals on its own. The options for each source are:

| Source | Future intervals | Mapping |
|---|---|---|
| Plain sensor or `input_number` (state only) | No | The same value applies to every interval |
| Sensor with a forecast attribute `[{start, end, value}]` | Yes, as far as the list goes | Each interval takes the value whose window contains its start. Beyond the list, use the fallback |
| Schedule helper | Yes, as a weekly pattern | The `schedule.get_schedule` action returns the weekly blocks. Each block can carry custom `data`, for example `{"grid_fee": 0.0412}`. This was verified in the installed HA 2026.10 `components/schedule/__init__.py`. Gaps use a default value |
| Time windows in the integration's own options | Yes | The same lookup, done directly |

Concerns:
- When a referenced entity changes, recompute the totals. The cache stays wholesale-only.
- Define the behaviour when a value is `unavailable`, `unknown` or not numeric.
- Check or choose the unit.
- Match intervals in the bidding-zone local time.
- Earlier intervals of today are recomputed with the current referenced value.

Templates that use `states()` only know the current value, so they have the same limitation.
