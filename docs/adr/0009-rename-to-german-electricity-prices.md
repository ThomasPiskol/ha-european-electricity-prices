# Rename the integration to German Electricity Prices

Status: accepted on 2026-12-19. Supersedes [ADR-0005](0005-rename-to-european-electricity-prices.md).

ADR-0005 chose "European Electricity Prices" because the integration would cover
every ENTSO-E bidding zone. That direction is dropped: the integration covers
only the DE-LU bidding zone and instead combines several data sources (ENTSO-E,
SMARD and Energy-Charts). It is renamed to **German Electricity Prices**, with
the domain `german_electricity_prices` and the repository
`ha-german-electricity-prices`. The name still avoids "Grid", "ENTSO-E" and any
other single data source. Luxembourg remains covered as part of the DE-LU
bidding zone.

There have been no releases, so the domain changes now without a migration;
existing development entries are removed and added again. Renaming later would
break users' entities, automations and dashboards.

## Consequences

Epic documents written before this rename keep the old name as a historical
record.
