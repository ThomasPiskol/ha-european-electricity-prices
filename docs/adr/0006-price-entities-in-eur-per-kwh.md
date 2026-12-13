# Price entities use EUR/kWh; the example chart shows ct/kWh

Status: accepted on 2026-12-13.

Consumers usually think in ct/kWh, but every price entity, the `prices`
attribute and the `get_prices` action use EUR/kWh, the zone currency per kWh.
Home Assistant's Energy Dashboard validates only the `/kWh` suffix of a price
entity's unit and treats the state as an amount of the configured currency, so
a `ct/kWh` entity would be accepted silently and produce costs 100× too high.
Home Assistant has no monetary unit conversion to correct this. EUR/kWh also
matches the core Nord Pool, EnergyZero, easyEnergy and Tibber integrations. The
ct/kWh preference is met in presentation: the example ApexCharts card
multiplies by 100 and labels its series ct/kWh. Evidence is in
[the price unit research](../2026-12-13-price-unit-research/research.md).

## Considered options

- ct/kWh entities: familiar values, but a silent 100× error in the Energy
  Dashboard.
- Additional ct/kWh entities, or an option to switch the unit: more entities or
  options to maintain, and users must know which entity the Energy Dashboard
  needs. Deferred; users can add a template sensor if they need ct/kWh entities.
