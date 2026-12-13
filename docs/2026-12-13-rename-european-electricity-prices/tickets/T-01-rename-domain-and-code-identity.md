# T-01 - Rename domain and code identity

Status: resolved
Epic: `rename-european-electricity-prices`; plan, dependency graph and
integration record in [tickets.md](../tickets.md).

**Stories:** US-01; US-03 criteria 3 and 4.
**Prerequisites:** none.
**Outcome:** The integration loads, is configured and behaves exactly as
before, under domain `european_electricity_prices` and name **European
Electricity Prices**, and everything that executes against the domain follows.
**Kind:** code (refactor under existing behavior tests, TDD red → green).

## Acceptance criteria

1. `custom_components/grid_price/` is moved to
   `custom_components/european_electricity_prices/` (with its existing brand
   assets, unchanged until T-02); `DOMAIN`, manifest `domain` and `name`,
   module docstrings, device name, `services.yaml` selector and translations
   use the new identity.
2. Python identifiers with the old name use the `ElectricityPrices` prefix
   (for example `ElectricityPricesConfigEntry`, `ElectricityPricesData`,
   `ElectricityPricesDataUpdateCoordinator`, `ElectricityPricesEntity`,
   `ElectricityPricesScheduleEntity`, `ElectricityPricesSensor`,
   `ElectricityPricesFlowHandler`, `ElectricityPricesOptionsFlow`).
3. Tests import from the new package and assert the new identity: device name
   **European Electricity Prices**, default entity IDs
   `sensor.european_electricity_prices_*` and
   `binary_sensor.european_electricity_prices_tomorrow_data_available`, and
   cache storage keys `european_electricity_prices.<entry_id>`. No test is
   removed or weakened.
4. The example card [apexcharts-price-chart.yaml](../../../examples/apexcharts-price-chart.yaml)
   uses the new entity IDs and title, and its test passes.
5. `scripts/demo-drive`, `scripts/demo-seed-cache`,
   `scripts/demo-offline/sitecustomize.py`, `scripts/develop` and
   `config/configuration.yaml` use the new domain, `EEP_DEMO_*` environment
   variables and the default directory `/tmp/european-electricity-prices-demo`.

## Verification evidence

- Red: update the tests' expected identity first and record that the suite
  fails against the old package.
- Green: full `pytest -q`, `ruff check` and `ruff format --check` pass after
  the rename.
- The leftover-name check restricted to `custom_components tests examples
  scripts config/configuration.yaml` prints nothing.
