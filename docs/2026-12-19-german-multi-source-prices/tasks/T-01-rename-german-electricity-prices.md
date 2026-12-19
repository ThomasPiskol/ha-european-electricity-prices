# T-01: Rename to German Electricity Prices

Status: resolved

- **ID:** T-01
- **Stories:** US-01 (criteria 1 and 2)
- **Prerequisites:** none

## Outcome

The integration is German Electricity Prices with the domain
`german_electricity_prices`, as decided in
[ADR-0009](../../adr/0009-rename-to-german-electricity-prices.md). Behavior is
otherwise unchanged.

## Acceptance criteria

1. The package moves to `custom_components/german_electricity_prices/`. The
   manifest domain and name, the device name, brand, translations (English and
   German), `services.yaml`, `hacs.json`, examples, scripts, README and
   CONTRIBUTING use the new name.
2. Identifiers, docstrings and strings that say "European" are renamed.
   Neutral names such as `ElectricityPricesDataUpdateCoordinator` stay.
3. ADR-0008's example entity ID uses the new prefix. Documents in epics dated
   before 2026-12-19 and ADR-0005 are unchanged.
4. Repository URLs keep pointing to the current repository; T-12 changes them.

## Verification

- The existing tests pass unchanged except for the domain and package path.
- `git grep -i "european.electricity.prices"` finds only historical
  documents, ADR-0005, ADR-0009, this epic's documents and repository URLs.

## Definition of done

See the [shared definition of done](../tasks.md#shared-definition-of-done).
