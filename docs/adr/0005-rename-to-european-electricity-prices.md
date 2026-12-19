# Rename the integration to European Electricity Prices

Status: superseded by [ADR-0009](0009-rename-to-german-electricity-prices.md); accepted on 2026-12-13.

The integration was named "Grid Price" (domain `grid_price`). It is renamed to
**European Electricity Prices**, with the domain `european_electricity_prices`
and the repository `ha-european-electricity-prices`, because it will cover
every ENTSO-E bidding zone and later compare a dynamic tariff with a fixed
tariff. "Grid" is avoided because it suggests network charges, which are only
one future surcharge, not the day-ahead price. "ENTSO-E" is avoided because the
project is not affiliated with ENTSO-E, and because an existing community
integration already uses the `entsoe` domain.

The domain, entity ID prefix, brand icon and repository change together while
the integration is private and unused. Renaming the domain later would break
users' entities, automations and dashboards.

## Consequences

Epic documents written before the rename (`docs/2026-12-06-*`,
`docs/2026-12-12-*`) keep the old name as a historical record.
