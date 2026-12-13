# ApexCharts price chart

Status: **Approved as a whole set on 2026-12-13.**
Epic ID: `apexcharts-price-chart`.
Integration branch: `epic/apexcharts-price-chart`, starting commit
`0dc1da97153e5eaef13e4de00eb8d314389429e1`.

## Problem statement

As a Home Assistant operator using Grid Price, I want a column chart of
today's and tomorrow's day-ahead prices on my dashboard, drawn with
[apexcharts-card](https://github.com/RomRider/apexcharts-card), so that I can
see when electricity is cheap or expensive. Today the full price schedule is
only available as action response data, which a dashboard card cannot read.
Adding the chart must take as little effort as possible. I also want to compare
past prices with my past consumption, but the current price is recorded only
for the recorder's purge window and produces no long-term statistics.

Use the [project vocabulary](../GLOSSARY.md), in particular **Price schedule**
and **Price horizon**. The chart shows a price schedule, not a forecast.
[ADR 0004](../adr/0004-expose-price-schedule-on-price-horizon-sensor.md)
records how the schedule is exposed and why it is not recorded. The existing
behavior described in the [README](../../README.md) and in
[ADR 0001](../adr/0001-separate-price-validity-from-refresh-health.md) is
unchanged unless a story says otherwise.

## Out of scope

- A custom Lovelace card, dashboard strategy or any other frontend code.
- Support for apexcharts-card v3 pre-releases or charting cards other than
  apexcharts-card.
- Changing the `grid_price.get_prices` action, the refresh policy or the
  availability rules of existing entities.
- Recording the `prices` attribute, importing historical prices, or keeping
  15-minute detail beyond the recorder's purge window.
- Long-term statistics for the next price and daily statistic sensors.
- Aligning the chart's day boundaries with Berlin delivery days for browsers in
  other time zones (documented only).

## Shared acceptance requirements

- The `prices` entries use the `get_prices` action's vocabulary: `start` and
  `end` as UTC ISO 8601 instants (start inclusive, end exclusive) and `price`
  in EUR/kWh, sorted by `start`.
- Only verified cached intervals appear. Missing intervals stay gaps and are
  never shown as `0`. Nothing contacts ENTSO-E to produce chart data.
- Default entity IDs are those Home Assistant generates from the English names.
- No token value or token-bearing URL appears in code, docs, logs or demo output.

## Stories

### US-01 Price schedule for charts

As an operator, I can read today's and tomorrow's price schedule from an entity
attribute, so that a dashboard card can draw it.

Acceptance criteria:

1. A new sensor named **Price horizon** (default ID
   `sensor.grid_price_price_horizon`) is enabled by default, is not diagnostic,
   and has the timestamp device class.
2. Its state is the price horizon: the end of the uninterrupted run of
   intervals that starts with the interval containing the present instant. A
   later interval after a gap does not extend it.
3. When no interval contains the present instant, the state is unknown, but
   the sensor stays available and still publishes its `prices` attribute.
4. The `prices` attribute lists every cached interval of today's Berlin
   delivery day, including past ones, followed by tomorrow's when they are known.
   It is an empty list when nothing is cached.
5. Complete, partial and gapped schedules appear exactly as cached. A
   `no_data` day contributes no entries.
6. The state and the attribute follow the cached schedule at interval
   boundaries, at Berlin midnight and after each refresh, without contacting
   ENTSO-E.
7. The `prices` attribute is excluded from the recorder.
8. The README's entity table describes the sensor and its attribute.

Suggested evidence: sensor tests with a frozen clock for the complete, partial,
gap, `no_data`, empty and midnight-rollover cases, and a check of the entity's
unrecorded attributes.

### US-02 Long-term price statistics

As an operator, I can compare historic prices with my historic consumption
beyond the recorder's purge window.

Acceptance criteria:

1. `sensor.grid_price_current_price` has state class `measurement`, so Home
   Assistant builds long-term statistics for it.
2. Other price sensors keep having no state class.
3. A README section explains that long-term statistics are hourly mean, minimum
   and maximum, and that 15-minute detail is kept only within the recorder's
   purge window. It points to the statistics-graph card and to the Energy
   dashboard's "entity with current price" option.

Suggested evidence: a sensor test asserting the state classes, and README
review.

### US-03 Paste-ready ApexCharts card

As an operator, I can add the price chart by installing apexcharts-card and
pasting one documented card configuration.

Acceptance criteria:

1. `examples/apexcharts-price-chart.yaml` contains a working apexcharts-card
   v2.x configuration. It shows a column chart from the browser's local start
   of today across 48 hours, a "now" marker, the current price in the header,
   and negative prices in a different color.
2. The card gets its data only from `sensor.grid_price_price_horizon`'s
   `prices` attribute and from `sensor.grid_price_current_price`, using a
   one-line `data_generator`.
3. A README section states the prerequisites (apexcharts-card v2.x installed
   through HACS, tested on v2.5.1), embeds the same YAML, and explains how to
   add it to a dashboard and adjust entity IDs.
4. The README explains how to show ct/kWh instead of EUR/kWh, that the chart's
   day boundaries follow the browser's time zone while delivery days are Berlin
   days, and that gaps appear as missing columns.
5. An automated check fails when the README's card YAML differs from the
   example file, when the file is not valid YAML, or when it references entity
   IDs other than the default ones above.

Suggested evidence: the sync test, and the epic demo in the devcontainer
showing the card rendered with offline data (negative prices, a gap, an empty
schedule) and live data.

## Notes

- The final epic demo runs Home Assistant in the devcontainer with
  apexcharts-card v2.5.1 loaded as a dashboard resource from `config/www/`
  instead of HACS, and checks the chart with browser screenshots. Live
  steps need `ENTSOE_SECURITY_TOKEN`.
- The prior epic's out-of-scope list excluded custom dashboard cards and
  long-term statistics import. This epic keeps both exclusions. US-02 only lets
  Home Assistant compile its own statistics.

## Approval record

The criteria above are kept as approved on 2026-12-13. Later decisions are
recorded here instead.

- **No ticket plan.** The epic was implemented directly from the approved
  stories, without `tickets.md`, ticket files or per-ticket reports. A plan
  written afterwards would only restate the commits, so none was made. The
  traceability is in the table below and in the [code review](code-review.md).
- **US-03 AC4 amended (operator-approved 2026-12-13).** The example card shows
  ct/kWh by default (`304cf2d`), and the README explains how to show EUR/kWh
  instead. The other parts of AC4 are unchanged.
- **Unplanned fix.** The demo found that ENTSO-E's unpublished-day answer now
  reads `No matching data found for Data item ...`. `17a573a` accepts it, with
  a client test. Without it, setup fails while tomorrow is unpublished.
- **Developer tooling.** `c8e8f69` adds the Home Assistant frontend to the
  development requirements so the devcontainer can serve dashboards for the
  demo. Operator behavior is unchanged.

| Story | Commits | Evidence |
| --- | --- | --- |
| US-01 | `c4b8288`, `9e33449` | `tests/test_sensor.py` (`test_price_horizon_*`: complete, gap, `no_data`, empty, midnight rollover, unrecorded attribute); demo Steps 1-5 |
| US-02 | `c4b8288`, `7288203` | `test_only_the_current_price_has_long_term_statistics`; README "Long-term statistics"; demo Step 5 |
| US-03 | `7288203`, `9e33449`, `304cf2d` | `tests/test_example_card.py` (valid YAML, default entities only, README embeds the file verbatim); demo Steps 0-4 |
