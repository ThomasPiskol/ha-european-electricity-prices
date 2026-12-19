# T-09: Change data sources in options

Status: resolved

- **ID:** T-09
- **Stories:** US-04
- **Prerequisites:** T-08

## Outcome

An operator adds and removes data sources and reorders the source priority
from the options menu.

## Acceptance criteria

1. The options menu adds **Data sources** and **Source priority** entries
   beside the surcharge entries.
2. **Data sources** is a multi-select. At least one source must stay selected.
   Selecting ENTSO-E without a stored token asks for the token and validates it.
3. **Source priority** lets the operator order the selected sources, in the
   same way surcharges are reordered.
4. Removing a source removes its entities from the entity registry and deletes
   its cache. Removing ENTSO-E also deletes the stored token.
5. The entry reloads after a change, and the combined price schedule follows
   the new source priority.
6. All new strings exist in English and German.

## Seams under test

- The options flow through Home Assistant's flow API, with
  `hass.config_entries`, the entity registry and `hass.states` after reload:
  catches stored options, cleanup and the effect on the combined price.

## Verification

- Options tests: add ENTSO-E with a valid and an invalid token, remove SMARD
  (its entities and cache are gone), reorder (the combined `data_source`
  changes), and reject removing the last source.

## Definition of done

See the [shared definition of done](../tasks.md#shared-definition-of-done).
