# T-07: Choose data sources at setup

Status: resolved

- **ID:** T-07
- **Stories:** US-03
- **Prerequisites:** T-04, T-05

## Outcome

An operator selects data sources when adding the integration, and the entry
runs one coordinator per selected source.

## Acceptance criteria

1. The user step offers ENTSO-E, SMARD and Energy-Charts as a multi-select,
   with all three preselected. Selecting none shows an error.
2. The source priority is stored as an ordered list, defaulting to ENTSO-E >
   SMARD > Energy-Charts restricted to the selected sources.
3. A token step appears and validates the token only when ENTSO-E is selected.
   An invalid token shows the existing errors.
4. One entry is allowed per Home Assistant instance, as today. The entry
   creates coordinators only for its selected sources.
5. Reauth is offered only when the entry uses ENTSO-E.
6. All new strings exist in English and German.

## Seams under test

- The config flow through Home Assistant's flow API: catches step order,
  validation and stored data. Misses runtime behavior.
- Entry setup through `hass.config_entries` with scripted sources: catches
  which coordinators exist.

## Verification

- Flow tests: only SMARD (no token step), all three sources, an invalid token,
  no source selected, and reauth for an entry with and without ENTSO-E.
- A setup test: an entry with SMARD and Energy-Charts sets up without a token.

## Definition of done

See the [shared definition of done](../tasks.md#shared-definition-of-done).
