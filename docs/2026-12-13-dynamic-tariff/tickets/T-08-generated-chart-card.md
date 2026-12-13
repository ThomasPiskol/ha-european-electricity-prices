# T-08 - Generate a detailed chart card

Status: resolved
Epic: `dynamic-tariff`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-06.
**Prerequisites:** T-02, T-04.
**Outcome:** Operators get ready-to-paste apexcharts-card YAML with one
stacked column per configured surcharge.
**Kind:** code.

## Acceptance criteria

1. A new action, `european_electricity_prices.get_chart_card`, takes a
   `config_entry_id` and returns `{"card": "<YAML string>"}`.
   - The response is read-only and never contacts ENTSO-E.
   - It is registered with the other actions, independently of loaded entries.
2. The card follows the example card's style: stacked, 48 h, "now" marker,
   ct/kWh. It contains:
   - a "Day-ahead price" column;
   - one column per surcharge in configured order, named after the
     surcharge;
   - a "Dynamic tariff" line.
3. The entity IDs come from the entity registry for this entry's price
   horizon and current price sensors, so renamed entities work.
4. With no surcharges, the card has only the day-ahead price column and the
   dynamic tariff line.
5. Surcharge names containing quotes, backslashes, colons or other YAML or
   JavaScript special characters produce valid YAML, and the data generator
   accesses the name correctly.
6. Missing, foreign or unloaded entries raise the existing translated errors.
7. `services.yaml` and both translations describe the action.

## TDD behaviors and concrete evidence

Seam S5. Parse the returned YAML and assert:

- the series order, names and entity IDs, with no surcharges and with three
  surcharges;
- renamed entity IDs;
- a name like `Netz "Nord": 1\` round-tripping into the generator's string
  literal;
- the error cases.

A demo step pastes the generated card into the devcontainer dashboard.

Run `python -m pytest -q tests/test_services.py tests/test_translations.py`
plus Ruff, then the full suite.

**Expected files:** `services.py` (or a card module), `services.yaml`, the
translations and `tests/test_services.py`.
