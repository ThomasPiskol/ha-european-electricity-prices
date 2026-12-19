# T-10: Services, chart card and preview

Status: resolved

- **ID:** T-10
- **Stories:** US-09
- **Prerequisites:** T-08

## Outcome

The services, the chart card and the surcharge preview work with the combined
price schedule.

## Acceptance criteria

1. `get_prices` returns the combined price schedule by default, with
   `data_source` on each interval. The response replaces the single refresh
   health with the refresh health of each selected source.
2. An optional `data_source` field returns that source's schedule and refresh
   health. A source the entry does not use raises a translated service
   validation error.
3. `get_chart_card` plots the combined price, using the entity IDs from the
   entity registry.
4. The surcharge preview in options uses the combined current interval.
5. `services.yaml` and the English and German strings describe the new field.

## Seams under test

- Service calls through `hass.services.async_call` with `return_response`:
  catches the response shape and validation. Misses entity internals.
- The generated chart card YAML: catches the entity used.

## Verification

- Service tests: the default response, a selected source, and an unselected
  source.
- A chart card test showing the combined current price entity.

## Definition of done

See the [shared definition of done](../tasks.md#shared-definition-of-done).
