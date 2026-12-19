# German multi-source prices

Status: **Approved as a whole set on 2026-12-19.**
Epic ID: `german-multi-source-prices`.
Epic branch: `epic/german-multi-source-prices`, starting commit
`b4cae37ca334de25ff6df4d9567fe80aa4ce3917`.

## Problem statement

As a Home Assistant operator in Germany, I want day-ahead prices for the DE-LU
bidding zone that stay available when one publisher is down or late. Today the
integration depends on ENTSO-E alone and needs a personal security token. I want
to select ENTSO-E, SMARD and Energy-Charts as data sources, see each source's
prices, and use one combined price that takes each interval from the first
source in my source priority that has it. The integration no longer aims to
cover every European bidding zone, so its name should say what it is.

Use the [project vocabulary](../GLOSSARY.md), in particular **Data source**,
**Source priority** and **Combined price schedule**. This epic records these
decisions:

- [ADR-0009](../adr/0009-rename-to-german-electricity-prices.md) renames the
  integration and supersedes ADR-0005.
- [ADR-0010](../adr/0010-sdac-only.md) removes the auction choice and
  supersedes ADR-0002.
- [ADR-0011](../adr/0011-combine-sources-per-instant-by-source-priority.md)
  defines how sources are combined.

ADR-0001 (price validity versus refresh health), ADR-0003 (refresh timing),
ADR-0004 (schedule on the price horizon sensor), ADR-0006 (EUR/kWh), ADR-0007
(dynamic tariff) and ADR-0008 (entity IDs follow the system language) still
apply. Existing behavior described in the [README](../../README.md) is
unchanged unless a story says otherwise.

## Out of scope

- Bidding zones other than DE-LU, and currencies other than EUR.
- The EXAA auction.
- Migrating config entries, entities or caches from `european_electricity_prices`.
- Comparing or reconciling prices when sources disagree.
- Next price, daily statistics or tomorrow-data availability for each source.
- Data sources other than ENTSO-E, SMARD and Energy-Charts.
- Live API tests in the automated test suite or CI.
- Configurable refresh intervals and a choice of SMARD resolution.
- Translations other than English and German.

## Shared acceptance requirements

- **Combination rule.** The combined price schedule takes, for each instant, the
  price of the highest-priority selected data source that holds a known price
  interval containing that instant. This applies whether the interval is fresh
  or restored from cache, and regardless of that source's refresh health.
  Missing values are gaps, never zero prices.
- **Independent sources.** Each selected source has its own cache and refresh
  health. Each source refreshes under ADR-0003 with the SDAC expected
  publication time, 13:00 Berlin, including jitter, failure backoff and
  Retry-After. A failure in one source never affects another source's
  entities.
- **Prices.** Every price entity, whether per source or combined, reports the
  dynamic tariff in EUR/kWh with the entry's surcharges.
- **Attribution.** Every entity states its data source's attribution. The
  combined entities list those of all selected sources:
  - ENTSO-E: "Data: ENTSO-E Transparency Platform"
  - SMARD: "Data: Bundesnetzagentur | SMARD.de, CC BY 4.0"
  - Energy-Charts: "Data: Energy-Charts.info (Fraunhofer ISE), Bundesnetzagentur | SMARD.de, CC BY 4.0"
- **Translations.** Every user-facing string exists in English and German.
- **Token safety.** The security token is requested only when ENTSO-E is
  selected. No token value or token-bearing URL appears in code, docs, logs,
  reports or demo output.
- **Test evidence.** Automated tests use recorded or scripted responses only and
  never contact a real API.

## Stories

### US-01 Rename to German Electricity Prices

As an operator, I see the integration as **German Electricity Prices**, so that
its name matches its DE-LU scope.

Acceptance criteria:

1. The domain is `german_electricity_prices`. The package, display name, device
   name, brand and entity ID prefix, translations, services and documentation
   use the new name. Epic documents dated before 2026-12-19 keep the old name.
2. A new installation creates entity IDs prefixed `german_electricity_prices`
   (or the system-language equivalent under ADR-0008).
3. After the epic is approved, and only with the operator's confirmation, the
   GitHub repository is renamed to `ha-german-electricity-prices` and HACS
   metadata and links point to it.

Evidence: the existing test suite passes under the new domain. A search finds
no remaining `european_electricity_prices` outside historical documents.

### US-02 SDAC only

As an operator, I no longer choose a day-ahead auction. Every source reports
SDAC prices.

Acceptance criteria:

1. Setup and options no longer offer an auction choice.
2. ENTSO-E requests ask only for the SDAC sequence and reject any other series.
3. Refresh uses only the SDAC expected publication time.

Evidence: config-flow tests show no auction step. A price-client test rejects
an EXAA series.

### US-03 Choose data sources at setup

As an operator, I select which data sources to use and their source priority
when I add the integration, so that I can run it with or without an ENTSO-E
security token.

Acceptance criteria:

1. Setup offers ENTSO-E, SMARD and Energy-Charts as a multi-select. At least
   one source must be selected.
2. The default source priority is ENTSO-E > SMARD > Energy-Charts, and the
   sources the operator selects keep that relative order.
3. The security token is requested and validated only when ENTSO-E is
   selected. An entry with only SMARD and Energy-Charts completes without a
   token.
4. Reauth applies only to an entry that uses ENTSO-E.

Evidence: config-flow tests for an entry with only SMARD, an entry with all
three sources, an invalid token, and an entry with no source selected.

### US-04 Change data sources and source priority

As an operator, I can add and remove data sources and reorder the source
priority in the integration's options.

Acceptance criteria:

1. *Configure* offers entries for changing the selected sources and for
   reordering the source priority, beside the existing surcharge entries.
2. Adding ENTSO-E asks for and validates the security token. At least one
   source must remain selected.
3. Removing a source removes its entities from the entity registry and deletes
   its cache.
4. The entry reloads after a change. The combined price schedule follows the
   new source priority.

Evidence: options-flow tests for adding ENTSO-E, removing a source (including
entity cleanup), reordering, and rejecting the removal of the last source.

### US-05 Retrieve prices from SMARD

As an operator, I get DE-LU day-ahead prices from SMARD without credentials.

Acceptance criteria:

1. The integration reads SMARD's quarter-hour DE-LU day-ahead series (filter
   4169) and converts EUR/MWh to price intervals.
2. Null values are gaps. A delivery day with nulls is incomplete and is polled
   again.
3. HTTP errors, timeouts and malformed responses set the source's refresh
   health to failed and keep its known intervals.

Evidence: client tests with recorded SMARD responses for a complete day, a day
with nulls, a daylight-saving day, and error responses.

### US-06 Retrieve prices from Energy-Charts

As an operator, I get DE-LU day-ahead prices from Energy-Charts without
credentials.

Acceptance criteria:

1. The integration reads Energy-Charts `/price` for `bzn=DE-LU` and converts
   EUR/MWh to price intervals.
2. HTTP 429 is honored with Retry-After. Normal refresh stays within the
   documented limit of 2 requests per minute.
3. Errors, timeouts and malformed responses set the source's refresh health to
   failed and keep its known intervals.

Evidence: client tests with recorded Energy-Charts responses for a complete
day, a daylight-saving day, 429 with Retry-After, and malformed data.

### US-07 Per-source entities

As an operator, I see each selected source's prices and refresh health, so
that I can tell which source is late or failing.

Acceptance criteria:

1. Each selected source has these entities: current price, price horizon with
   its price schedule attribute, refresh status, and last successful refresh.
   They are named with the source, for example "SMARD current price".
2. Each source's entities depend only on that source's data and health.
3. Each entity has its source's attribution.

Evidence: sensor tests with scripted sources in which one source fails while
another succeeds.

### US-08 Combined price

As an operator, I use one set of price entities that draw each interval from
the first source in my source priority that has it.

Acceptance criteria:

1. These combined entities exist: current price, next price, daily statistics,
   price horizon with the combined price schedule, and tomorrow-data
   availability. They keep their current names.
2. The combination rule applies per instant. Intervals in one delivery day may
   come from different sources.
3. The current price and next price carry a `data_source` attribute. Each
   interval in the schedule attribute carries its data source.
4. With priority ENTSO-E > SMARD > Energy-Charts, if ENTSO-E and SMARD have no
   interval for the present instant, the current price comes from
   Energy-Charts.
5. Tomorrow-data availability is on when the combined price schedule covers
   all of tomorrow, even if no single source does.
6. The combined entities have no refresh health of their own.

Evidence: tests of the combined price schedule at its public seam, covering
priority order, gaps filled by a lower source, mixed resolutions, a cached
interval from a failing source, and a SMARD null. Sensor tests cover the
`data_source` attribute and tomorrow-data availability.

### US-09 Services and chart card use the combined price

As an operator, the services and the chart card work with the combined price
schedule.

Acceptance criteria:

1. `get_prices` returns the combined price schedule by default, with each
   interval's data source. An optional `data_source` field returns that one
   source's schedule, and an unselected source is rejected with a clear error.
2. `get_chart_card` plots the combined price.

Evidence: service tests for the default, a selected source and an unselected
source.

### US-10 Document and verify data sources

As an operator, I know where the prices come from, under which terms, and that
every source works against the real APIs.

Acceptance criteria:

1. The README describes the three data sources, the source priority, the
   combined price and the entity set. A data sources and licensing section
   links each license and notes that SMARD's licensing of wholesale prices is
   under review.
2. During the epic, a one-off manual check retrieves today and tomorrow from
   SMARD, Energy-Charts and ENTSO-E. ENTSO-E is checked with
   `ENTSOE_SECURITY_TOKEN`, which is never printed. The result is recorded in a
   task report.

Evidence: the README review and the recorded live-check report.

## Notes

- **Devices** (resolved at approval): all entities of an entry belong to one
  device, "German Electricity Prices". Entity IDs read, for example,
  `sensor.german_electricity_prices_smard_current_price`. A device per source
  would give short IDs, such as `sensor.smard_current_price`, which are more
  likely to collide with other integrations.
- ADR-0004 should be amended to say that each schedule interval also carries
  its data source. ADR-0008's example entity ID changes with the rename.
- SMARD and Energy-Charts both derive DE-LU prices from the same chain as
  ENTSO-E. A fallback therefore protects against outages and publication
  delays, not against wrong prices.
