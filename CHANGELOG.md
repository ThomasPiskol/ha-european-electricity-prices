# Changelog

Notable changes to German Electricity Prices, newest first.

Add new entries under `## Unreleased`. The release workflow renames that
heading to the new version and publishes the section as the GitHub release
notes (see [CONTRIBUTING](CONTRIBUTING.md#releases)).

## Unreleased

## v0.2.0 (2026-12-20)

### 2026-12-20: Scheduled surcharge changes

[Epic](docs/2026-12-20-scheduled-surcharge-changes/) ·
[Demo](docs/2026-12-20-scheduled-surcharge-changes/demo.md)

#### Features

- Enter a change of a surcharge ahead of time. A surcharge can have up to 10
  **scheduled values**, each with an effective date at 00:00 Berlin time. Every
  price uses the values in effect at the start of its interval, so the tariff
  switches by itself, including for prices published the day before
  ([README](README.md#scheduled-values)).
- The options menu has one **Surcharges** entry. It opens one list for all
  surcharges: drag to reorder, edit a surcharge and its scheduled values in a
  dialog, add and delete, and save everything with one Submit. The form
  describes every surcharge with its value timeline, and the preview prices the
  unsaved list ([README](README.md#manage-surcharges)).
- A change of a surcharge's kind is refused while it has scheduled values, and
  every problem names the surcharge it concerns.
- Existing surcharges keep working unchanged and need no action. The previous
  add, edit, remove and reorder entries are gone; their functions are in the
  list.

#### Infrastructure and cleanup

- Tests for the effective-date switch across daylight-saving days, the list
  form, its errors and the preview.

## v0.1.0 (2026-12-19)

### 2026-12-19: German multi-source prices

[Epic](docs/2026-12-19-german-multi-source-prices/) ·
[Demo](docs/2026-12-19-german-multi-source-prices/demo.md)

#### ⚠️ Action required

1. The integration is now **German Electricity Prices** with the domain
   `german_electricity_prices` ([ADR-0009](docs/adr/0009-rename-to-german-electricity-prices.md)).
   Remove an existing European Electricity Prices entry and add the new
   integration; entities, automations and dashboards that use the old entity
   IDs need updating.
2. `get_prices` no longer returns the top-level `refresh_status`,
   `last_successful_refresh` and `error_category`. Read each source's health
   from `data_sources` instead ([README](README.md#data-sources-and-source-priority)).
3. The GitHub repository is now `ThomasPiskol/ha-german-electricity-prices`.
   If you added it to HACS as a custom repository, use the new URL; GitHub
   redirects the old one.

#### Features

- Prices come from three data sources: ENTSO-E, SMARD and Energy-Charts.
  SMARD and Energy-Charts need no credentials; an ENTSO-E token is only asked
  for when ENTSO-E is selected.
- Choose the data sources at setup and change them in the options. Reorder
  the source priority there as well.
- The combined price entities use, for every instant, the price of the
  highest-priority source that has one, and carry a `data_source` attribute.
  A source's failure never affects the others.
- Each source also has its own current price, price horizon, refresh status and
  last successful refresh entities.
- `get_prices` returns the combined schedule with `data_source` on each
  interval and the refresh health of each source. An optional `data_source`
  field returns a single source's schedule.
- Only the SDAC day-ahead auction is used; the auction option is removed
  ([ADR-0010](docs/adr/0010-sdac-only.md)).
- Every entity states its data source's attribution, and the README lists each
  source's license terms.
- `scripts/live-check` also checks SMARD and Energy-Charts.

#### Infrastructure and cleanup

- Refresh, cache and retry state are kept per data source behind a
  source-neutral interface and error hierarchy.
- Tests cover the new sources with recorded API responses.
