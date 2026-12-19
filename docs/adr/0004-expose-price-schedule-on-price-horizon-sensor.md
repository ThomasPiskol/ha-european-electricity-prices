# Expose the price schedule on a dedicated price-horizon sensor, unrecorded

Status: accepted on 2026-12-13. Amended on 2026-12-19 by
[ADR-0011](0011-combine-sources-per-instant-by-source-priority.md); see
[Amendment](#amendment-2026-12-19-data-sources).

Dashboard charts such as apexcharts-card read entity attributes in the browser.
They cannot easily consume the `german_electricity_prices.get_prices` action's response, so the
cached price schedule for today and tomorrow is published as a `prices`
attribute. The attribute uses the action's `{start, end, price}` entries.

The attribute belongs to a dedicated timestamp sensor whose state is the
**price horizon**, not to the current price sensor. That keeps the current
price's entity details free of 190 or more raw entries, gives the new entity a
meaningful state, and lets users who do not chart prices disable it. The entity
ID and attribute shape become a contract that users' dashboards depend on.

The attribute is excluded from the recorder. Two days of 15-minute intervals
are about 17-18 KB, which exceeds Home Assistant's 16 KB attribute limit, and
recording the list again on every write would only duplicate history. Price
history comes from the current price sensor's state, which gains
`state_class: measurement` so that Home Assistant also keeps long-term
statistics.

## Considered options

- An attribute on the current price sensor needs one entity fewer, but clutters
  its entity details.
- An attribute on the tomorrow-data binary sensor would mix concerns, and that
  sensor's state does not describe the list.
- Ready-made `[timestamp_ms, price]` pairs would let the chart skip its data
  generator, but they would not match the action's vocabulary and would be
  useless outside a chart.

## Amendment 2026-12-19: data sources

With several data sources ([ADR-0011](0011-combine-sources-per-instant-by-source-priority.md)),
the decision above holds with these changes:

- **Each interval carries its data source.** Every entry of the combined price
  horizon sensor's `prices` attribute, and of the combined schedule returned by
  `get_prices`, gains `data_source` (`entsoe`, `smard` or `energy_charts`), the
  source whose price it is. Intervals of one delivery day may name different
  sources. The attribute is still excluded from the recorder; the extra key
  makes the entries larger, so the limit that motivated this decision applies
  even more.
- **A price horizon sensor exists once for each data source.** The combined
  price horizon sensor keeps its name and entity ID. Each selected source adds
  its own price horizon sensor, for example "SMARD price horizon", whose
  `prices` attribute is that source's own schedule, in the same shape without
  `data_source`. The combined sensor is the one the chart card plots.
- **`get_prices` returns the combined schedule by default.** Its response lists
  the refresh health of every source in `data_sources` instead of a single
  refresh status, and the optional `data_source` field returns one source's own
  schedule, health included.
