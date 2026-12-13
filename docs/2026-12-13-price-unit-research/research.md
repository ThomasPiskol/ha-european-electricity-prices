# Price unit research: EUR/kWh vs ct/kWh

Access date: **2026-12-13**. Sources were read from the `dev`/`master` branches
of each repository; line numbers are approximate and not pinned to commit SHAs.
Nothing was run against a live Home Assistant instance.

Labels: **Verified** (read in owning source), **Derived** (interpretation of
verified code), **Unverified** (not checked).

## Decision

Accepted on 2026-12-13: all price entities, the `prices` attribute and the
`get_prices` action stay in EUR/kWh. The example ApexCharts card shows ct/kWh.
Separate ct/kWh entities are not added. See
[ADR 0006](../adr/0006-price-entities-in-eur-per-kwh.md).

## Summary

- Keep **`<currency>/kWh` (EUR/kWh) as the native unit** of the price sensors.
- A `ct/kWh` price entity is **accepted by the Energy Dashboard without
  warning and yields costs 100× too high** (Derived from verified code below).
- Home Assistant has no energy-price device class and no monetary unit
  conversion, so a user cannot switch a EUR/kWh sensor to ct/kWh, or the
  reverse, in entity settings.
- Every core price integration checked, and the ENTSO-E custom integration,
  uses `<currency>/kWh`. Only the custom Nord Pool integration offers a cents
  option (`price_in_cents`, default off).
- To meet the ct/kWh preference, add **ct/kWh as an extra**: a second sensor
  set, or an option, documented as not suitable for the Energy Dashboard.

## 1. Home Assistant guidance

- **Verified:** `SensorDeviceClass.MONETARY` means "Amount of money", with an
  ISO 4217 currency code as its unit, and allows only `state_class: total`
  ([sensor/const.py][sensor-const], ~L316-322, ~L852). A price per kWh with
  `measurement` cannot use it. This matches the comment in
  [sensor.py](../../custom_components/european_electricity_prices/sensor.py).
- **Verified:** there is no price/tariff device class. Core price integrations
  set only `native_unit_of_measurement`, e.g.
  `f"{CURRENCY_EURO}/{UnitOfEnergy.KILO_WATT_HOUR}"` ([energyzero][energyzero]).
- **Verified:** HA core defines no `EUR/kWh` or `ct/kWh` constant, only
  currency symbols such as `CURRENCY_EURO = "€"` and `CURRENCY_CENT = "¢"`
  ([const.py][ha-const], ~L598-601).
- **Unverified:** whether the developer docs give explicit guidance on price
  units. None was found.

## 2. Energy Dashboard integration

**Validation** ([energy/validate.py][energy-validate]):

```python
ENERGY_PRICE_UNITS = tuple(
    f"/{unit}" for units in ENERGY_USAGE_UNITS.values() for unit in units
)
...
if unit is None or not unit.endswith(allowed_units):
    issues.add_issue(hass, unit_error, entity_id, unit)
```

- **Verified:** only the `/kWh`, `/MWh` or `/Wh` suffix is checked. The
  currency prefix is not, so `ct/kWh` passes with no repair issue.

**Cost calculation** ([energy/sensor.py][energy-sensor], ~L688-720):

```python
energy_price_unit = energy_price_state.attributes.get(
    UNIT_OF_MEASUREMENT, ""
).partition("/")[2]
# For backwards compatibility we don't validate the unit of the price
# If it is not valid, we assume it's our default price unit.
```

- **Verified:** only the part after `/` is read, and only that energy
  denominator is converted (`_convert_energy_price`).
- **Derived:** the state is treated as an amount of the configured currency.
  A state of `25` with unit `ct/kWh` is billed as 25 EUR/kWh, so costs come
  out 100× too high and nothing warns about it.
- **Verified:** gas and water price entities follow the same suffix-only
  pattern (`GAS_PRICE_UNITS`, `WATER_PRICE_UNITS`).

## 3. Other integrations

| Integration | Native unit | Cents option |
|---|---|---|
| Core Nord Pool ([source][core-nordpool]) | `f"{currency}/kWh"` | No |
| Core EnergyZero ([source][energyzero]) | `€/kWh` | No |
| Core easyEnergy ([source][easyenergy]) | `€/kWh` | No |
| Core Tibber ([source][tibber]) | Unit from the API, e.g. `EUR/kWh` | No |
| JaccoR/hass-entso-e ([sensor][entsoe-sensor], [const][entsoe-const]) | `f"{currency}/kWh"` or `/MWh` | No |
| custom-components/nordpool ([source][custom-nordpool]) | Currency/kWh by default | `price_in_cents`, default `False` |
| Octopus Energy, UK ([source][octopus]) | `GBP/kWh` | No |

**Unverified:** aWATTar, Frank Energie and Zonneplan, and how the custom Nord
Pool cents option behaves in the Energy Dashboard. By the code in section 2,
it would be accepted and then miscomputed.

## 4. Workarounds available to users

- A template sensor computing `state * 100` with `unit_of_measurement: ct/kWh`
  is standard HA behaviour. **Unverified** in this pass.
- Display precision is configurable through `suggested_display_precision` or
  per entity in the UI. This does not change the unit.
- HA offers no monetary unit conversion, so the unit cannot be changed in the
  entity settings.

## 5. Options for this integration

| Option | Pros | Cons |
|---|---|---|
| EUR/kWh only (current) | Correct in the Energy Dashboard. Matches core and ENTSO-E conventions. | Values like `0.1234` are less familiar to consumers. |
| ct/kWh only | Matches how consumers and bills quote prices. | Silent 100× Energy Dashboard error. Breaks the documented chart and automation values. |
| EUR/kWh native plus ct/kWh extra (recommended) | Correct dashboard data and the familiar display unit. | More entities or an option to maintain. Users must be told which entity to use for the Energy Dashboard. |

Implementation notes for the recommended option:

- Name the cent entities clearly.
- Consider disabling them by default.
- Derive the cent unit from the zone currency instead of hard-coding EUR.
- Keep `state_class: measurement` and no device class.
- Document that only the `<currency>/kWh` sensor belongs in the Energy
  Dashboard.

[sensor-const]: https://github.com/home-assistant/core/blob/dev/homeassistant/components/sensor/const.py
[ha-const]: https://github.com/home-assistant/core/blob/dev/homeassistant/const.py
[energy-validate]: https://github.com/home-assistant/core/blob/dev/homeassistant/components/energy/validate.py
[energy-sensor]: https://github.com/home-assistant/core/blob/dev/homeassistant/components/energy/sensor.py
[core-nordpool]: https://github.com/home-assistant/core/blob/dev/homeassistant/components/nordpool/sensor.py
[energyzero]: https://github.com/home-assistant/core/blob/dev/homeassistant/components/energyzero/sensor.py
[easyenergy]: https://github.com/home-assistant/core/blob/dev/homeassistant/components/easyenergy/sensor.py
[tibber]: https://github.com/home-assistant/core/blob/dev/homeassistant/components/tibber/sensor.py
[entsoe-sensor]: https://github.com/JaccoR/hass-entso-e/blob/master/custom_components/entsoe/sensor.py
[entsoe-const]: https://github.com/JaccoR/hass-entso-e/blob/master/custom_components/entsoe/const.py
[custom-nordpool]: https://github.com/custom-components/nordpool/blob/master/custom_components/nordpool/sensor.py
[octopus]: https://github.com/BottlecapDave/HomeAssistant-OctopusEnergy/blob/develop/custom_components/octopus_energy/electricity/current_rate.py
