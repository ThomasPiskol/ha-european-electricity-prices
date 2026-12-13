# T-10 - Translate entity names

Status: resolved
Epic: `dynamic-tariff`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-07, US-02 (AC5).
**Prerequisites:** T-02.
**Outcome:** Entity names and the names of existing state attributes come
from the translation files, so they appear in German on a German system.
**Kind:** code (entity descriptions, translation files and check).

## Acceptance criteria

1. Every sensor and binary sensor entity description has a `translation_key`
   and no hardcoded `name`. Its name is in `translations/en.json` and
   `translations/de.json` under `entity.<platform>.<translation_key>.name`.
2. English names are unchanged:

   | Key | English | German |
   |---|---|---|
   | current_price | Current price | Aktueller Preis |
   | next_price | Next price | Nächster Preis |
   | today_minimum_price | Minimum price today | Tiefstpreis heute |
   | today_maximum_price | Maximum price today | Höchstpreis heute |
   | today_average_price | Average price today | Durchschnittspreis heute |
   | price_horizon | Price horizon | Preishorizont |
   | refresh_status | Refresh status | Aktualisierungsstatus |
   | last_successful_refresh | Last successful refresh | Letzte erfolgreiche Aktualisierung |
   | tomorrow_data_available | Tomorrow data available | Daten für morgen verfügbar |

   "Preis" means the dynamic tariff, as in ADR 0007.
3. The existing `auction` and `prices` attributes have translated names under
   `state_attributes`. `error_category` stays as it is.
4. Entity IDs are unchanged in an English system. Entities already in the
   entity registry keep their entity IDs. New entities in a German system get
   entity IDs in German, as in ADR 0008.
5. The device name stays "European Electricity Prices", untranslated.
6. An automated check fails when an entity description has a hardcoded
   `name`, or when its `translation_key` has no name in `translations/en.json`.

## TDD behaviors and concrete evidence

Seams S2 and S6.

- The guard check fails against the current hardcoded names and passes once
  every description uses a translation key.
- The existing entity ID assertions in the sensor and binary sensor tests pass
  unchanged, which shows that English names and IDs are unchanged.
- With the system language set to German, a new entry's current price entity
  has the name "Aktueller Preis" and a German entity ID.
- An entity registered before the change keeps its entity ID after a reload.

Run `python -m pytest -q tests/test_translations.py tests/test_sensor.py
tests/test_binary_sensor.py` plus Ruff, then the full suite.

**Expected files:** `sensor.py`, `binary_sensor.py`, the translations,
`tests/test_translations.py`, `tests/test_sensor.py` and
`tests/test_binary_sensor.py`.
