# T-02 report: Remove the auction choice

## Changes

- Config flow: the setup form asks for the token only; the options flow has no
  `auction` menu entry or step. New entries are created with empty options.
  `async_validate` and `async_fetch_delivery_days` lost their auction argument.
  The `retry` argument of `async_validate` existed only for the options auction
  step, so it was removed with it.
- Translations (`translations/en.json`, `translations/de.json`; the integration
  has no `strings.json`): removed the auction field and description, the
  options menu entry and step, the `auction` selector and the `auction` state
  attribute name. The live-check hint no longer mentions the auction.
- ENTSO-E client: `Auction` enum removed. Requests ask for `SDAC_SEQUENCE`
  ("1") only and any series with another sequence raises
  `EntsoeInvalidDocumentError`. `EntsoePriceClient` takes no auction argument.
- Refresh: `expected_publication(day)`, `days_to_request(schedules, now, *,
  pending_verification)` and `next_refresh(schedules, now)` use the SDAC gate
  closure (12:00 Berlin, so 13:00 publication) only.
- Runtime data: removed `entry_auction`, `CONF_AUCTION` and the auction key of
  the prefetched and verified stores. A stored `auction` option on an entry is
  never read.
- Price cache: no longer writes an `auction` field. A cache written by an
  earlier version for another auction (`auction` other than `sdac`) is still
  discarded as outdated, so EXAA prices cannot appear as SDAC prices. A missing
  field means SDAC.
- Sensor: the current price sensor no longer has the `auction` attribute (it
  would always be `sdac`).
- Docs: README (setup, configure, attributes, menu, refresh timing),
  CONTRIBUTING.md (auction/refresh lock sentence), GLOSSARY (Day-ahead auction,
  Expected publication time), ADR-0003 (SDAC time only, pointer to ADR-0010).
  Demo scripts `demo-drive` and `demo-seed-cache` no longer use the auction.
- Untouched: epics dated before 2026-12-19, ADR-0002 (already superseded by
  ADR-0010), `tasks.md`, task `Status:` lines.

## Tests

- `test_price_client.py`: the EXAA test became
  `test_requests_only_sdac_and_rejects_an_exaa_series` (request carries
  sequence 1; a sequence 2 series is invalid). It passed immediately because
  the previous SDAC client already rejected sequence 2.
- `test_refresh.py`: SDAC-only publication test and `next_refresh` without an
  auction (red first: `TypeError`).
- `test_config_flow.py`: setup form holds only the token
  (`test_setup_asks_only_for_the_token_and_validates_it`); options menus have no
  `auction` entry; new entries have empty options (all red first). Removed
  the auction validation tests, and the two options tests on retry sharing with
  refresh, because the options flow no longer contacts ENTSO-E.
- `test_lifecycle.py`: `test_stored_auction_option_is_ignored` (red first: the
  cache was discarded) and `test_cache_of_another_auction_is_never_served`
  (guards the legacy cache; passed immediately).
- `test_sensor.py`: no `auction` attribute (red first); `test_translations.py`
  and `conftest.py` adjusted.

## Commands run

- Baseline `python -m pytest -q`: 260 passed.
- `python -m pytest -q`: 254 passed.
- `python -m ruff check .`: all checks passed.
- `python -m ruff format . --check`: 186 files already formatted.
- `grep -i "auction|exaa"` outside historical epics and ADR-0002/0003/0010: only
  the intentional SDAC explanations and the legacy-cache handling.

## Deviations and open points

- The task named `async_fetch_day`; the client's public method is
  `async_fetch`, which is what the test uses.
- The `auction` sensor attribute was removed although no acceptance criterion
  names it; it was EXAA-only information.
- A stale `auction` key stays in an entry's options when the options flow saves
  surcharges (other options are kept as before). It is never read.
- No live ENTSO-E check was run.
