# Entity IDs follow the system language

Status: accepted on 2026-12-13.

Entity names come from the translation files through translation keys, not
from hardcoded English names. Home Assistant derives the entity ID of a newly
registered entity from the entity name in the system language when that
language supports native entity IDs, which includes German. We accept this
default: on a new installation with German as the system language, entity IDs
are German, for example `sensor.european_electricity_prices_aktueller_preis`.
Entity IDs already in the entity registry keep their value, because the
registry tracks entities by unique ID. English names stay as they were. The
device name "European Electricity Prices" is a brand name and is not
translated, so the entity ID prefix is the same in every language.

Documentation and examples show the English entity IDs and state that they
follow the system language. Code that needs the entity IDs, such as the
generated chart card, reads them from the entity registry.

## Considered options

- Force English entity IDs by overriding the suggested object ID: gives
  predictable IDs across languages, but works against the platform convention
  and against what German-speaking users expect from other integrations.
- Keep hardcoded English names: no ID change, but German-speaking operators
  could not use the whole integration in German (US-07).
