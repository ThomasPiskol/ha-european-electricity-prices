# Rename to European Electricity Prices

Status: **Approved as a whole set on 2026-12-13.**
Epic ID: `rename-european-electricity-prices`.
Integration branch: `epic/rename-european-electricity-prices`, starting commit
`8dba42d5`.

## Problem statement

The integration is called "Grid Price" (domain `grid_price`, repository
`ha-grid-price`). The name is wrong for what it provides and for where it is
heading: it exposes **day-ahead prices**, not network charges. Later epics will
add every ENTSO-E **bidding zone**, **surcharges** (including network charges)
and a comparison of a **dynamic tariff** with a **fixed tariff**. The
integration is still private and has no users, so the domain can change now at
no migration cost.

The decisions are recorded in
[ADR 0005](../adr/0005-rename-to-european-electricity-prices.md). The terms
used here are defined in the [glossary](../GLOSSARY.md).

## Out of scope

- Any behavior change: bidding zones, auctions, refresh policy, entities'
  states and attributes, and the `get_prices` response stay as they are.
- Further bidding zones, surcharges and the tariff comparison (later epics).
- Migrating existing installations or config entries; there are none.
- Rewriting epic documents dated before this epic, which keep the old name.
- Changing the manifest version (stays `0.1.0`) or publishing a release.

## Shared acceptance requirements

- New identity: display name **European Electricity Prices**, domain
  `european_electricity_prices`, repository
  `ThomasPiskol/ha-european-electricity-prices`.
- Neither "grid" nor "ENTSO-E" appears in the name. ENTSO-E remains named
  as the data source, with the existing non-affiliation statement.
- Outside `docs/2026-12-06-*`, `docs/2026-12-12-*`, ADR 0005 and the glossary's
  _Avoid_ lists, no tracked file contains `grid_price`, `grid-price`,
  `Grid Price` or `GridPrice`.
- Python identifiers carrying the old name use the prefix `ElectricityPrices`
  (for example `ElectricityPricesDataUpdateCoordinator`).
- Demo script environment variables use the prefix `EEP_DEMO_*` instead of
  `GP_DEMO_*`.
- No token value or token-bearing URL appears in code, docs, logs or demo output.

## Stories

### US-01 Integration identity

As an operator, I add and use the integration under its new name, so that what
I see in Home Assistant matches what it provides.

Acceptance criteria:

1. The integration is found and added as **European Electricity Prices**; its
   config entry and device use that name and the domain
   `european_electricity_prices`.
2. Default entity IDs are those Home Assistant generates from the new device
   name, for example `sensor.european_electricity_prices_current_price` and
   `sensor.european_electricity_prices_price_horizon`.
3. The action is `european_electricity_prices.get_prices`, with an unchanged
   response; its entry selector and error messages use the new name.
4. All existing behavior is unchanged: the full test suite and linters pass
   after the rename, with no test removed or weakened.

Suggested evidence: the existing behavior tests, run against the new domain,
plus a config-flow test asserting the entry's domain and title and a sensor
test asserting a default entity ID.

### US-02 Brand icon

As an operator, I recognise the integration by an icon that fits its new name.

Acceptance criteria:

1. Several icon proposals without grid imagery are shown to the maintainer,
   and the one selected is used; nothing is committed before the selection.
2. The selected icon is installed as the integration's brand icon in the
   sizes Home Assistant expects (`icon.png` 256×256, `icon@2x.png` 512×512,
   square, transparent background), replacing the old icon.

### US-03 Repository and documentation

As a maintainer or reader, I find the project under its new name everywhere
outside the historical record.

Acceptance criteria:

1. The GitHub repository is renamed to `ha-european-electricity-prices`, and
   the local `origin` remote points to the new URL.
2. The manifest's documentation and issue-tracker URLs, `hacs.json`, the
   README (including HACS installation steps and examples), CONTRIBUTING,
   issue templates, `.devcontainer.json`, the example ApexCharts card and the
   development configuration use the new name, domain, entity IDs and URLs.
3. Development and demo scripts use the new domain and renamed defaults (for
   example `/tmp/european-electricity-prices-demo`).
4. The example card, using the renamed entities, still passes its test.

### US-04 Clean development instance

As the maintainer, I run the development Home Assistant without leftovers from
the old domain.

Acceptance criteria:

1. Stale `grid_price` config entries, devices, entities and cached schedules
   are removed from the untracked development configuration.
2. After a restart, the integration is added under its new name with a real
   **security token**, and the current price, price horizon and
   `get_prices` action work.

## Notes

- The price cache's storage key derives from the domain, so it moves
  automatically. Because there are no users, the old cache is not migrated.
- GitHub redirects the old repository URL after the rename, but links are
  updated anyway rather than relying on the redirect.
