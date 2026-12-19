# Price entities report the dynamic tariff

Status: accepted on 2026-12-13.

Users can configure an ordered list of surcharges. Every price the integration
reports is the **dynamic tariff**: the current, next and daily minimum, maximum
and average price entities, the `prices` attribute and the `get_prices`
action. With no surcharges configured, the dynamic tariff equals the day-ahead
price, so existing behaviour is unchanged. The day-ahead price stays visible
only inside the **price breakdown**: each `prices` and `get_prices` record
gains `day_ahead_price` and a `surcharges` mapping of surcharge name to
surcharge amount, and the current price sensor exposes the same two
attributes for its interval.

This amends [ADR-0004](0004-expose-price-schedule-on-price-horizon-sensor.md):
`price` in the attribute and the action now means the dynamic tariff, and the
records are larger but still unrecorded. Units stay EUR/kWh per
[ADR-0006](0006-price-entities-in-eur-per-kwh.md). The integration has no users
yet, so changing the meaning in place is cheap now and avoids a second set of
entities that users would have to choose between, for example for the Energy
Dashboard, which needs the price the customer pays.

## Considered options

- Separate dynamic tariff entities beside unchanged day-ahead entities: keeps
  the wholesale view as entity states, but doubles the entities and the
  attribute size, and leaves users to pick the right one.
