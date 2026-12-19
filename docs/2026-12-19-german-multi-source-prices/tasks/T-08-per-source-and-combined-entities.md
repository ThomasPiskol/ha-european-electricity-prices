# T-08: Per-source and combined entities

Status: resolved

- **ID:** T-08
- **Stories:** US-07, US-08
- **Prerequisites:** T-06, T-07

## Outcome

Each selected source has its own entities, and the combined entities use the
combined price schedule.

## Acceptance criteria

1. Each selected source has these entities: current price, price horizon with
   the price schedule attribute, refresh status, and last successful refresh.
   They are named with the source, for example "SMARD current price".
2. The combined entities are current price, next price, daily statistics,
   price horizon with the combined price schedule, and tomorrow-data
   availability. Their names and keys are unchanged. They have no refresh
   status or last successful refresh entity of their own.
3. The combined current and next price carry a `data_source` attribute. Each
   interval in the combined schedule attribute carries `data_source`, which
   amends ADR-0004 (recorded in T-11).
4. All entities belong to one device, "German Electricity Prices". Unique IDs
   include the source key for per-source entities.
5. Every entity has its source's attribution, and the combined entities list
   those of all selected sources.
6. Combined entities update when any source's coordinator updates and at
   interval boundaries.
7. Every price entity reports the dynamic tariff with the entry's surcharges.

## Seams under test

- Entity states and attributes through `hass.states`, with scripted sources:
  catches naming, attributes, attribution, independence of sources and
  combined behavior. Misses HTTP.

## Verification

- One source fails while another succeeds: the failing source's refresh
  status is an error, the other's is OK, and the combined current price comes
  from the healthy source.
- The US-08 example (ENTSO-E and SMARD without the present interval) gives a
  combined current price from Energy-Charts with `data_source: energy_charts`.
- Tomorrow-data availability is on when only the combination covers tomorrow.
- The entity IDs of a new entry with English as the system language.

## Definition of done

See the [shared definition of done](../tasks.md#shared-definition-of-done).
