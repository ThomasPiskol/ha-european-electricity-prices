# Expose the price schedule on a dedicated price-horizon sensor, unrecorded

Status: accepted on 2026-12-13.

Dashboard charts such as apexcharts-card read entity attributes in the browser.
They cannot easily consume the `european_electricity_prices.get_prices` action's response, so the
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
