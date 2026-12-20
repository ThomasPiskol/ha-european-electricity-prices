# German Electricity Prices

A read-only [Home Assistant](https://www.home-assistant.io/) custom integration
that shows **day-ahead electricity prices for the Germany/Luxembourg
(DE-LU) bidding zone** and turns them into **your dynamic tariff** by adding the
surcharges from your bill. The prices come from up to three **data sources**:
the [ENTSO-E Transparency Platform](https://transparency.entsoe.eu/) (needs your
own API token), [SMARD](https://www.smard.de/) and
[Energy-Charts](https://www.energy-charts.info/) (no credentials).

- **Data sources**: select any of the three. Each one has its own entities and
  refresh health, and one **combined price** takes every interval from the first
  source in your **source priority** that has it, so one late or failing
  publisher does not leave you without a price.
- **Price sensors**: current, next, and today's minimum, maximum and average
  price, in EUR/kWh and ready for the Energy dashboard.
- **Surcharges**: fixed amounts and percentages (for example VAT), managed in
  one list in the UI with a live preview, and **scheduled values** that switch
  a surcharge on a known date, such as a levy that changes on 1 January.
- **Tomorrow's prices**: a sensor that turns on once tomorrow's complete
  schedule is known, and an action that returns the full schedule to your
  automations.
- **Charts**: a price schedule with a per-surcharge breakdown and an action
  that generates a ready-made [apexcharts-card](https://github.com/RomRider/apexcharts-card).
- **Robust refresh**: cached prices survive restarts and outages of a data
  source, and refresh-health sensors tell you how current each source's data is.
- English and German interface.

![Price chart showing the day-ahead price and surcharges stacked under the dynamic tariff line](docs/2026-12-19-german-multi-source-prices/screenshots/18-readme-example-chart-card.png)

*The [example chart card](#price-chart-with-apexcharts) with live prices and two example surcharges, rendered with apexcharts-card v3.2.0.*

German Electricity Prices never controls devices. It is an independent project and is **not**
affiliated with, sponsored by or endorsed by ENTSO-E, the Bundesnetzagentur
(SMARD), Fraunhofer ISE (Energy-Charts), their members, the owners of the price
data or Home Assistant.

> **Day-ahead prices are wholesale prices, and your tariff is more.** Without
> surcharges, every price entity reports the wholesale day-ahead price, which
> excludes supplier margins, network charges, taxes, levies and VAT. Add your
> surcharges (see [Surcharges and the dynamic tariff](#surcharges-and-the-dynamic-tariff))
> and every price entity reports the **dynamic tariff**: the day-ahead price
> plus your surcharges, the price you pay per kWh. The integration calculates
> prices per kWh only. It does not know your standing charges, compare tariffs
> or calculate bills. See the
> [decision record](docs/adr/0007-price-entities-report-the-dynamic-tariff.md).

> **Data sources:** all price data is the SDAC day-ahead result for DE-LU, and
> comes directly from the APIs of the
> [ENTSO-E Transparency Platform](https://transparency.entsoe.eu/),
> [SMARD](https://www.smard.de/) (Bundesnetzagentur) and
> [Energy-Charts](https://www.energy-charts.info/) (Fraunhofer ISE), whichever
> you select. Each source has its own terms; see
> [Data sources and licensing](#data-sources-and-licensing). **SMARD's licensing
> of wholesale prices is under review.**

## Contents

- [Requirements](#requirements)
- [Data sources and source priority](#data-sources-and-source-priority)
- [Get an ENTSO-E token](#get-an-entso-e-token)
- [Installation](#installation)
- [Setup](#setup)
- [Entities](#entities)
- [Surcharges and the dynamic tariff](#surcharges-and-the-dynamic-tariff)
- [The `german_electricity_prices.get_prices` action](#the-german_electricity_pricesget_prices-action)
- [The `german_electricity_prices.get_chart_card` action](#the-german_electricity_pricesget_chart_card-action)
- [How prices are interpreted](#how-prices-are-interpreted)
- [Refresh, cache and offline restarts](#refresh-cache-and-offline-restarts)
- [Automation example](#automation-example)
- [Price chart with ApexCharts](#price-chart-with-apexcharts)
- [Long-term statistics](#long-term-statistics)
- [Troubleshooting](#troubleshooting)
- [Data sources and licensing](#data-sources-and-licensing)
- [Contributing](#contributing)
- [Project documents](#project-documents)
- [License](#license)

## Requirements

- Home Assistant **2026.10.4 or newer** (the version this integration is built
  and tested against; `hacs.json` records it as the minimum), which brings its
  own Python. HACS **2.0.5 or newer** if you install through HACS.
- Only to use ENTSO-E as a data source: an ENTSO-E Transparency Platform
  account with RESTful API access and a security token (see below). SMARD and
  Energy-Charts need no account.
- Outbound HTTPS access from Home Assistant to the hosts of the data sources
  you select: `web-api.tp.entsoe.eu` (ENTSO-E), `www.smard.de` (SMARD) and
  `api.energy-charts.info` (Energy-Charts).

Only the DE-LU bidding zone (`10Y1001A1001A82H`) is supported. Other zones,
the EXAA auction, standing charges, tariff comparison, intraday markets and
historical prices are out of scope.

## Data sources and source priority

All three data sources publish the **same SDAC day-ahead result** for DE-LU,
along one chain: ENTSO-E, then SMARD, then Energy-Charts. They differ in
availability and timing, not in price, so a fallback protects against outages
and publication delays, not against wrong prices. Prices of different sources
are never compared or reconciled.

| Data source | Credentials | Resolution observed | Notes |
| --- | --- | --- | --- |
| **ENTSO-E** (`entsoe`) | Your ENTSO-E security token | 15 minutes | The original publisher. Answers slowly (15 to 30 seconds). |
| **SMARD** (`smard`) | None | 15 minutes | The Bundesnetzagentur's market data portal. Slots that are not yet published are `null` and are treated as gaps, so a delivery day with nulls is incomplete and is polled again. |
| **Energy-Charts** (`energy_charts`) | None | 15 minutes | Fraunhofer ISE's API. Allows 2 requests per minute and answers HTTP 429 with a `Retry-After` delay, which is honored. A delivery day that is not published yet is answered with HTTP 404 and is treated as "no data", not as a failure. |

Each source keeps its **own resolution**; the integration does not resample (see
[How prices are interpreted](#how-prices-are-interpreted)).

The **source priority** is the order of the selected sources, most preferred
first. The default is ENTSO-E, SMARD, Energy-Charts, and the sources you select
keep that relative order. The **combined price schedule** takes, **for each
instant**, the price of the first source in the priority that holds a known
price interval containing that instant, whether it was just fetched or restored
from the cache, and whatever that source's refresh health is. Intervals of one
delivery day can therefore come from different sources, and each interval of the
combined schedule names its source in `data_source`. A missing value, such as a
SMARD `null`, is a gap and never a zero price. The [decision
record](docs/adr/0011-combine-sources-per-instant-by-source-priority.md) has
the reasoning.

Example: with the default priority, if ENTSO-E and SMARD have no interval for
the present instant but Energy-Charts has, the combined current price comes
from Energy-Charts, and its `data_source` attribute says so.

Every source refreshes independently (see
[Refresh, cache and offline restarts](#refresh-cache-and-offline-restarts)),
and a failure in one source never affects another source's entities.

## Get an ENTSO-E token

Only needed if you select ENTSO-E. Each installation fetches directly from
ENTSO-E with the token of its own operator. There is no shared project token.

1. Register and verify an account on the
   [Transparency Platform](https://transparency.entsoe.eu/).
2. Email `transparency@entsoe.eu` with the subject `RESTful API access` and the
   email address of your registered account.
3. After ENTSO-E confirms access (their help page mentions up to three working
   days; German Electricity Prices cannot influence this), sign in, open **My Account
   Settings** and generate a security token. ENTSO-E's
   [token help](https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188)
   is the authoritative description.

Treat the token like a password: do not paste it into issues, logs or
automations.

## Installation

### Manual

1. Copy the folder `custom_components/german_electricity_prices` of this repository into the
   `custom_components` folder of your Home Assistant configuration directory
   (create it if it does not exist), so that
   `<config>/custom_components/german_electricity_prices/manifest.json` exists.
2. Restart Home Assistant.

### HACS (custom repository)

The repository is public, so HACS can install it as a custom repository. No
HACS default-list submission or release exists yet, so HACS installs from the
default branch.

1. In HACS, open the three-dot menu, choose **Custom repositories**, enter
   `https://github.com/ThomasPiskol/ha-german-electricity-prices` and select the type
   **Integration**.
2. Search for **German Electricity Prices** in HACS, download it and restart Home Assistant.

## Setup

1. Go to **Settings > Devices & services > Add integration** and select
   **German Electricity Prices**.

   ![Setup form with the three data sources selected](docs/2026-12-19-german-multi-source-prices/screenshots/01-setup-data-sources.png)
2. Choose the data sources: ENTSO-E, SMARD and Energy-Charts, all preselected.
   At least one is required. The selected sources keep this order as their
   source priority, most preferred first. SMARD and Energy-Charts need no
   credentials.
3. If ENTSO-E is selected, enter your ENTSO-E security token. The field is
   masked, and this step is skipped without ENTSO-E.
4. Submit. When a token was entered, German Electricity Prices performs a real
   price request to validate it before it creates the entry. ENTSO-E often needs
   15 to 30 seconds to answer, so the form stays busy for that long (the form
   says so); the prices it fetched are reused for the first refresh. Home
   Assistant then shows its standard **Name and assign** step for the new
   **German Electricity Prices** device; you can skip it.

Each selected data source runs its own refresh. Setup succeeds as long as at
least one of them delivers prices or has valid cached prices; a data source that
fails keeps retrying by itself. The combined entities use whatever the working
sources know, and each source has its own entities (see [Entities](#entities)).

Prices are the SDAC day-ahead prices, the coupled European auction with gate
closure at 12:00 Berlin time, which every data source publishes. ENTSO-E
requests ask for the SDAC series only, and any other series is rejected as
invalid.

Only one DE-LU entry can exist. To change the data sources, their priority or
the surcharges later, use **Configure** on the entry (see
[Change data sources and their priority](#change-data-sources-and-their-priority)
and [Surcharges and the dynamic tariff](#surcharges-and-the-dynamic-tariff));
the entry reloads.

When ENTSO-E rejects the token, Home Assistant marks the entry as needing
re-authentication (**Settings > Devices & services**). Enter a new token; the
entry, entities and their IDs stay unchanged. An entry that does not use
ENTSO-E has no token and is never asked to re-authenticate.

Removing the entry also deletes its cached prices.

### Change data sources and their priority

Go to **Settings > Devices & services**, open the German Electricity Prices
entry and choose **Configure**. The menu offers, before **Surcharges**:

- **Data sources**: a multi-select of ENTSO-E, SMARD and Energy-Charts showing
  the current selection. At least one source must stay selected. A source you
  add ranks last in the source priority. Adding ENTSO-E asks for the security
  token and checks it with a live request, as at setup, unless a token is
  already stored. Removing a source asks for confirmation first.
- **Source priority**: pick a data source and its new position. It only appears while two or more sources are
  selected. The combined entities take, for each moment, the price of the
  first source in this order that knows it.

After a change the entry reloads. A removed source's entities are deleted from
the entity registry and its cached prices are deleted; removing ENTSO-E also
deletes the stored security token. Sources that stay selected are not asked for
prices they have already fetched and that are still fresh.

## Entities

All entities share one device, "German Electricity Prices". There are two
kinds:

- **Combined entities** use the combined price schedule ([decision
  record](docs/adr/0011-combine-sources-per-instant-by-source-priority.md)):
  for each instant, the price of the first selected data source, in your source
  priority, that has an interval for it. Their names have no source in them.
- **Data source entities** exist once for each selected data source and show
  only that source's prices and refresh health. Their names start with the
  source, for example "SMARD current price".

Every entity carries the attribution of its data source, for example
"Data: Bundesnetzagentur | SMARD.de, CC BY 4.0" for the SMARD entities. The
combined entities list the attributions of all selected data sources, separated
by semicolons. The entity IDs below are the defaults Home Assistant
generates from the names; they can differ if you rename entities or if IDs are
already taken.

**Entity IDs follow the system language.** Home Assistant builds the ID of a
new entity from its name in the system language, so on a system set to German
the entities are created with German IDs, for example
`sensor.german_electricity_prices_aktueller_preis` instead of
`sensor.german_electricity_prices_current_price`. This applies when the
entities are first created. Entities that are already registered keep their
IDs when the language changes. The device name is a brand name and is not
translated, so every ID starts with `german_electricity_prices`. This
document and the example card show the English IDs. See the
[decision record](docs/adr/0008-entity-ids-follow-system-language.md).

Prices are in **EUR/kWh**, not ct/kWh. Home Assistant's Energy dashboard
assumes a price entity's state is in your currency per kWh and does not check
the currency part of the unit. A ct/kWh sensor would be accepted silently and
make every cost 100 times too high. The [price chart](#price-chart-with-apexcharts)
example converts to ct/kWh for display. See the
[decision record](docs/adr/0006-price-entities-in-eur-per-kwh.md).

Every price below is the **dynamic tariff**: the day-ahead price plus your
[surcharges](#surcharges-and-the-dynamic-tariff), rounded to 6 decimal places.
With no surcharges it equals the day-ahead price.

### Combined entities

| Entity ID | Meaning | Unit/state |
| --- | --- | --- |
| `sensor.german_electricity_prices_current_price` | Dynamic tariff of the interval containing the present instant. Attributes: `day_ahead_price` (EUR/kWh), `surcharges`, a mapping of each surcharge name to its amount (EUR/kWh) in the order they are applied (empty without surcharges), and `data_source`, the data source the interval comes from (`entsoe`, `smard` or `energy_charts`). The attributes are absent while the sensor is unavailable. Home Assistant keeps [long-term statistics](#long-term-statistics) for it. | EUR/kWh |
| `sensor.german_electricity_prices_next_price` | Dynamic tariff of the interval that starts exactly where the current one ends, including the first interval of tomorrow when known. Its `data_source` attribute names the source of that interval. | EUR/kWh |
| `sensor.german_electricity_prices_minimum_price_today` | Lowest dynamic tariff of today's delivery day. | EUR/kWh |
| `sensor.german_electricity_prices_maximum_price_today` | Highest dynamic tariff of today's delivery day. | EUR/kWh |
| `sensor.german_electricity_prices_average_price_today` | Average dynamic tariff of today's delivery day, **weighted by interval duration**. | EUR/kWh |
| `sensor.german_electricity_prices_price_horizon` | The **price horizon**: where known prices run out, that is the end of the uninterrupted run of intervals that starts with the current one. A later interval after a gap does not extend it. Unknown, but still available, while no interval covers the present instant. Its `prices` attribute lists the cached price schedule of today's Berlin delivery day, including past intervals, followed by tomorrow's when known. Each entry has `start`, `end` (UTC ISO 8601, start inclusive, end exclusive), `price` (the dynamic tariff), `day_ahead_price` and `surcharges` (name to amount, in order), all prices in EUR/kWh, and `data_source`, the source the interval comes from, sorted by `start`, like the [action](#the-german_electricity_pricesget_prices-action) returns them. Missing intervals are absent, never `0`; the list is empty when nothing is cached. The attribute is **not recorded** in history. Used by the [price chart](#price-chart-with-apexcharts). | timestamp |
| `binary_sensor.german_electricity_prices_tomorrow_data_available` | On only when the combined price schedule covers **all** of tomorrow's delivery day, even if no single data source does. | on/off |

The combined entities have no refresh status of their own; refresh health is
reported for each data source.

### Data source entities

For each selected data source, shown here for SMARD (`smard`); the ENTSO-E
entities use `entso_e` and the Energy-Charts entities `energy_charts`.

| Entity ID | Meaning | Unit/state |
| --- | --- | --- |
| `sensor.german_electricity_prices_smard_current_price` ("SMARD current price") | Dynamic tariff of the interval of this source that contains the present instant. Unavailable when this source has no such interval, whatever the other sources have. Attributes `day_ahead_price` and `surcharges` as for the combined current price. | EUR/kWh |
| `sensor.german_electricity_prices_smard_price_horizon` ("SMARD price horizon") | The price horizon of this source's own intervals. Its `prices` attribute is this source's price schedule, in the same form as the combined one but without `data_source`. Not recorded in history. | timestamp |
| `sensor.german_electricity_prices_smard_refresh_status` (diagnostic) | Health of this source's latest refresh: `ok`, `pending` or `error`. Attribute `error_category` is empty unless there is a failure. | enum |
| `sensor.german_electricity_prices_smard_last_successful_refresh` (diagnostic) | Time of this source's latest refresh in which every requested day succeeded. | timestamp |

A source's own current price does not feed long-term statistics; the combined
current price does.

Availability rules:

- A price sensor is **unavailable** when no known interval covers the instant.
  An unavailable price is never shown as `0`.
- The three daily statistics are unavailable unless today's schedule is
  complete. Partial days produce no statistics.
- The refresh-health entities and the price horizons are always available so
  that you can see why prices are unavailable.
- The combined entities update whenever any data source's refresh finishes, and
  at interval boundaries and at Berlin midnight from the cached schedules; this
  contacts no data source. A source that fails or is late never makes another
  source's entities unavailable, and the combined entities use the other
  sources' known prices.

## Surcharges and the dynamic tariff

A **surcharge** is a named charge added to the day-ahead price, such as a
supplier markup, network charges, levies or VAT. The prices the integration
reports are the **dynamic tariff**: the day-ahead price plus all surcharges,
which is what you pay per kWh. Everything is calculated locally from the cached
day-ahead prices, so changing a surcharge never contacts a data source.

### The three kinds of surcharge

| Kind | You enter | Amount added for each interval |
| --- | --- | --- |
| **Fixed amount** | ct/kWh, may be negative | The entered amount. |
| **Percentage of the day-ahead price** | %, plus the option *Use the absolute day-ahead price* | The percentage of the interval's day-ahead price. It keeps the sign of the day-ahead price. With the option set it uses the price without its sign, so a negative day-ahead price still adds a positive amount. |
| **Percentage of the subtotal** | % | The percentage of the price so far, that is the day-ahead price plus every surcharge above it in the list. Use it for VAT. |

Percentages range from -100 % to +1000 %. Names must be different, ignoring
case, and you can have up to 20 surcharges. A surcharge's value can change on a
known date with [scheduled values](#scheduled-values).

### Calculation order and VAT

For each price interval the subtotal starts at the day-ahead price. The
surcharges are applied **in the order of the list**, each one to the running
subtotal. A surcharge's amount is the subtotal after it minus the subtotal
before it, and the dynamic tariff is the final subtotal. The calculation is
exact: nothing is clamped, amounts are signed, and only the reported values are
rounded to 6 decimal places.

Enter every value **net of VAT**, and add **VAT last** as a *percentage of the
subtotal*, so that it applies to everything above it. The order matters for
percentages of the subtotal: VAT placed before a fixed charge would not be
charged on that fixed charge.

### Illustrative German example

> **Illustrative only.** The values below show how the calculation works. They
> are **not** your tariff. Take the amounts and percentages from your own
> electricity bill or your supplier's price sheet.

For a day-ahead price of 8.41 ct/kWh (0.0841 EUR/kWh), with these surcharges in
this order:

| Step | Kind | Value | Amount | Subtotal |
| --- | --- | --- | --- | --- |
| Day-ahead price | | | | 8.41 ct |
| Network charges | Fixed amount | 12 ct/kWh | +12 ct | 20.41 ct |
| Stromsteuer | Fixed amount | 2.05 ct/kWh | +2.05 ct | 22.46 ct |
| VAT | Percentage of the subtotal | 19 % | +4.2674 ct | 26.7274 ct |

The dynamic tariff is **26.7274 ct/kWh, reported as 0.267274 EUR/kWh**. The
`surcharges` attribute then holds `Network charges: 0.12`,
`Stromsteuer: 0.0205` and `VAT: 0.042674` (EUR/kWh).

### Negative day-ahead prices

Day-ahead prices can be negative, and nothing is clamped to zero. With the same
three surcharges:

| Day-ahead price | Subtotal before VAT | VAT amount | Dynamic tariff |
| --- | --- | --- | --- |
| 8.41 ct | 22.46 ct | +4.2674 ct | 26.7274 ct |
| -5 ct | 9.05 ct | +1.7195 ct | 10.7695 ct |
| -20 ct | -5.95 ct | **-1.1305 ct** | **-7.0805 ct** |

When the subtotal is negative, a percentage of the subtotal gives a negative
amount, and the dynamic tariff can be negative. Whether this matches how your
supplier bills negative prices is for you to check. For a *percentage of the
day-ahead price*, 3 % of -5 ct is -0.15 ct, and +0.15 ct with the option *Use
the absolute day-ahead price*.

### Manage surcharges

Go to **Settings > Devices & services**, open the German Electricity Prices
entry and choose **Configure**. The menu offers **Data sources**, **Source
priority** (with two or more sources) and **Surcharges**. **Surcharges** opens
one form for everything about surcharges:

- The **description** lists every stored surcharge in the order it is applied,
  with its kind, its value and its scheduled values, for example
  `2. Network charges, fixed amount: 9.85 ct/kWh → from 2027-01-01: 9.12`.
- The **list** shows one row per surcharge with its name. **Drag a row** to
  change the order, in which the surcharges are applied. The pencil opens the
  row's dialog, the bin deletes the row **without asking for confirmation**,
  and **Add** adds a surcharge at the end of the list. Nothing is stored until
  you press **Submit**, so closing the form without it, for example after an
  accidental delete, changes nothing.
- The **row dialog** has the name, the kind (see
  [the three kinds](#the-three-kinds-of-surcharge)), the value, the switch
  *Use the absolute day-ahead price* and the
  [scheduled values](#scheduled-values). The value has no fixed unit, because
  Home Assistant cannot change a field's unit with the kind: enter ct/kWh for a
  fixed amount, and % for a percentage, with decimals such as 2.05 if you need
  them. The switch only applies to a *percentage of the day-ahead price* and is
  ignored for the other kinds. Press **Save** in the dialog, and **Submit** in
  the form.
- The labels inside a row dialog follow Home Assistant's language: German for
  German, English for every other language.

**Submit** checks the whole list. It refuses, and saves nothing, when a name is
empty or used twice (ignoring case), when there are more than 20 surcharges,
when a percentage is out of range or a value is not a number, and for the
problems of [scheduled values](#scheduled-values). The message above the list
names the surcharge it concerns, and the list keeps what you entered. An empty
list is valid and removes all surcharges.

While you edit, the form shows a **preview** of what the current price would be
with the list as it stands, before you submit it. It shows a general error
instead of a price while the list is not valid, and "No current price is known
yet." when no cached interval covers the present instant.

Saving reloads the entry and **recalculates every cached interval**, including
the earlier intervals of today, without any request to a data source. Values already
recorded in your history and long-term statistics are not changed.

### Scheduled values

When a charge changes on a known date, for example a levy that changes by law
on 1 January, enter the new value ahead of time instead of editing the
surcharge on that day. In the row dialog of the surcharge, add a **scheduled
value** with an **effective date** (a date picker) and the new value.

- **When it applies.** A scheduled value starts at **00:00 Europe/Berlin** on
  its effective date, the start of the delivery day. Each price interval uses
  the value in effect at the interval's **start**: the latest scheduled value
  whose effective date is not after it, or the surcharge's own value (the
  **base value**) before the first effective date. So the prices published the
  afternoon before the change already use the new value for tomorrow, while
  today's prices keep the old one, and this holds for every price the
  integration reports: the current and next price, the daily statistics, the
  price horizon, the action and the chart card. Daylight-saving days change
  nothing about this.
- **Several values.** Each surcharge has up to **10** scheduled values with
  different effective dates. They are stored and shown in date order,
  whatever order you entered them in.
- **Past and today's dates** are accepted and apply to every interval from that
  date onwards, which recalculates the cached intervals from that date.
- **Superseded values stay** until you delete them. Nothing is removed
  automatically.
- **Introducing or abolishing a surcharge:** use the value **0**. A surcharge
  that starts on a date has the base value 0 and a scheduled value from that
  date; one that ends has a scheduled value of 0, and the price breakdown shows
  0 for it.
- **The kind cannot change while a surcharge has scheduled values**, because
  its values would silently change meaning between ct/kWh and %. Delete the
  scheduled values first, or add a new surcharge. A surcharge is recognized by
  its name, ignoring case: a renamed surcharge counts as a new one, and
  deleting a surcharge and adding one with the same name in one Submit counts
  as a kind change.
- A scheduled value of a percentage kind must be between -100 % and +1000 %,
  like the base value.
- The preview shows the current price only, so a value that takes effect in the
  future does not change it. The description's timeline and, after Submit, the
  `prices` attribute of the price horizon show it.

Only the value can be scheduled, not the name, kind or position, and the
effective time is always the start of a Berlin delivery day.

## The `german_electricity_prices.get_prices` action

Returns the cached schedule of one delivery day as **response data**. By
default it is the **combined price schedule** of all data sources of the entry,
with the `data_source` of each interval. It reads only the cache and never
contacts a data source, so it is cheap to call repeatedly.

| Field | Description |
| --- | --- |
| `config_entry_id` | The German Electricity Prices entry (pick it in the UI, or see the automation example for a template). |
| `day` | `today` or `tomorrow`, as **Berlin** delivery days. |
| `data_source` | Optional: `entsoe`, `smard` or `energy_charts`. Returns only that source's own schedule and refresh health instead of the combined schedule. |

Because it only returns a response, call it from **Developer tools > Actions**
or with `response_variable` in a script or automation. A response looks like
this (synthetic, illustrative values only; the real list covers the whole day):

```yaml
zone: DE_LU
delivery_date: "2026-06-01"
timezone: Europe/Berlin
currency: EUR
unit: EUR/kWh
status: complete            # complete | partial | no_data
data_sources:               # refresh health of each source in the response
  - data_source: entsoe     # entsoe | smard | energy_charts
    refresh_status: error   # ok | pending | error
    last_successful_refresh: "2026-05-31T11:07:12+00:00"   # or null
    error_category: communication   # null, or one of the categories listed in Troubleshooting
  - data_source: smard
    refresh_status: ok
    last_successful_refresh: "2026-05-31T12:05:00+00:00"
    error_category: null
intervals:
  - start: "2026-05-31T22:00:00+00:00"
    end: "2026-05-31T22:15:00+00:00"
    price: 0.267274         # the dynamic tariff
    day_ahead_price: 0.0841
    surcharges:             # name -> amount, in the order they are applied
      Network charges: 0.12
      Stromsteuer: 0.0205
      VAT: 0.042674
    data_source: smard      # the source this interval of the combined schedule comes from
  - start: "2026-05-31T22:15:00+00:00"
    end: "2026-05-31T22:30:00+00:00"
    price: 0.107695
    day_ahead_price: -0.05
    surcharges:
      Network charges: 0.12
      Stromsteuer: 0.0205
      VAT: 0.017195
    data_source: smard
```

- `intervals` is sorted by `start`; `start` is inclusive and `end` exclusive,
  both UTC.
- `price` is the **dynamic tariff** and `day_ahead_price` the wholesale price.
  `surcharges` maps each surcharge name to its amount in the order they are
  applied; it is `{}` without surcharges, and then `price` equals
  `day_ahead_price`. All three are in EUR/kWh, rounded to 6 decimal places, and
  within that rounding `day_ahead_price` plus the amounts equals `price`.
  The example above uses the [illustrative surcharges](#illustrative-german-example),
  not a real tariff.
- `data_sources` lists the refresh health of each data source in the response,
  in source priority order: every source of the entry by default, only the
  requested one with `data_source`. The combined schedule is built from the
  known prices of all sources, whatever their refresh health, so read each
  source's `refresh_status` to see whether it is up to date.
- Each interval of the combined schedule carries `data_source`, the source
  whose price it is. With the `data_source` field, the intervals are that
  source's own and have no `data_source`.
- `complete` means uninterrupted coverage of the whole delivery day.
  `partial` contains only verified intervals. `no_data` means no price is known
  for the day (yet) and `intervals` is empty. Check `status` before
  trusting the list. For the combined schedule, `status` describes the
  combination, so `complete` can hold even when no single source is complete.
- The action **fails with an error** rather than returning an empty success
  when the entry is unknown or not loaded, `day` is invalid, `data_source` is a
  source the entry does not use, or nothing is cached for that delivery day
  (for example tomorrow before the first request was made).

## The `german_electricity_prices.get_chart_card` action

Returns a ready-to-paste [apexcharts-card](#price-chart-with-apexcharts) as the
response itself: the response is the card configuration, with `type:` at the top
level. The card plots the **combined price**: it
reads the combined price horizon and current price sensors, not those of a
single data source. The card stacks one stepped area for the
day-ahead price and **one stepped area per configured surcharge**, in the order
they are applied and named after the surcharge, under a line for the dynamic
tariff.
It has the style of the [example card](#price-chart-with-apexcharts): 48 hours,
a "Now" marker, the current price in the header, negative values in red and
everything in ct/kWh. It reads only the cache and never contacts a data source.

| Field | Description |
| --- | --- |
| `config_entry_id` | The German Electricity Prices entry (pick it in the UI). |

To use it, call the action from **Developer tools > Actions**, copy the whole
response, then edit a dashboard, add a **Manual** card and paste it. The
entity IDs in the card are read from the entity registry, so renamed entities
and German entity IDs work. The card is plain text: **generate it again after
you change your surcharges**. Surcharge names with quotes, backslashes, colons
or other special characters are written safely. The action fails with an error
when the entry is unknown or not loaded, or when its price sensors cannot be
found. It needs apexcharts-card v3.0.0 or later.

## How prices are interpreted

- **Native intervals.** Prices keep each data source's own resolution (15, 30 or
  60 minutes). German Electricity Prices does not assume 24 hourly prices,
  resample, invent missing intervals or clamp values. When this integration's
  live response shape was checked, the current DE-LU data of all three sources
  was published in 15-minute intervals; do not hard-code a count.
- **Delivery days are Berlin days, timestamps are UTC.** "Today" and
  "tomorrow" are calendar days in `Europe/Berlin`, whatever time zone your Home
  Assistant uses. Schedule timestamps are UTC. For example, the Berlin delivery
  day `2026-06-01` runs from `2026-05-31T22:00:00+00:00` to
  `2026-06-01T22:00:00+00:00`. On daylight-saving days the day lasts 23 or 25
  hours and German Electricity Prices does not force 24.
- **Negative prices are real.** They are kept as published and are never
  clamped to zero.
- **Currency and unit.** All data sources publish EUR per MWh. German Electricity Prices divides by
  1,000 without rounding the stored values, so 100 EUR/MWh is 0.1 EUR/kWh and
  -50 EUR/MWh is -0.05 EUR/kWh. The conversion is the only change made to the
  stored day-ahead prices; surcharges are added on top when the price is
  reported.
- **Wholesale first, then your surcharges.** The day-ahead price is a wholesale
  price. Without surcharges no taxes, fees or supplier margin are included;
  with them, every reported price is the
  [dynamic tariff](#surcharges-and-the-dynamic-tariff). The cache only ever
  holds the day-ahead prices.
- **Daily statistics** use today's complete delivery day. Minimum and maximum
  are over the dynamic tariffs of its intervals; the average weights each
  tariff by how long it applies.
- **Validity versus health.** Whether a known price still applies (its
  interval has not ended) is separate from whether the latest refresh worked.
  A failed refresh does not invalidate prices already known for intervals that
  have not ended, and expired intervals are never carried forward. Read
  each data source's refresh status and last successful refresh entities to see
  how recent its data is. The combined entities do not depend on refresh health:
  they use every known interval of every selected source, also those of a
  source whose refresh failed.

## Refresh, cache and offline restarts

- A **complete** day is treated as final and is not refetched on a timer. A
  restart or a reload fetches again, which is how a rare correction arrives.
  The exception is the reload that follows a change of your surcharges: it
  recalculates from the cache and makes no request to a data source, as long as
  today's and tomorrow's complete schedules were already verified since Home
  Assistant started. A day that is missing or was only restored from the cache
  and not yet verified is requested as usual.
- Every data source refreshes on its own, under the same schedule. Today is
  polled every 15 minutes until it is complete. Tomorrow is not
  requested before it is normally published, one hour after the SDAC gate
  closure (13:00 Berlin), then every 15 minutes until
  it is complete. The roll-over at Berlin midnight is local and fetches
  nothing.
- After communication or server errors, retries back off from one minute up to
  one hour. A rate-limit response (HTTP 429) is honored using the source's
  `Retry-After` (all three sources, waiting at least one minute for SMARD and
  Energy-Charts and ten minutes for ENTSO-E; Energy-Charts allows 2 requests per
  minute). Unusable, conflicting or rejected data is retried hourly.
  Authentication failures of ENTSO-E stop its retries and ask you for a new
  token. A delivery day that a source has not published yet is not a failure:
  SMARD's `null` slots, a day missing from SMARD's weekly files and
  Energy-Charts' "no content available" answer all leave the day incomplete,
  and the source is polled again.
- The current and next delivery-day schedules and the last successful refresh
  time are saved in Home Assistant's storage
  (`.storage/german_electricity_prices.<entry id>.<source>`, for example
  `.entsoe`, `.smard` or `.energy_charts`; one file per data
  source). The token and raw responses are not stored there.
- After a restart, valid cached prices are restored and used immediately, even
  if the data source is unreachable. Its refresh status entity is `pending` until the
  first refresh attempt finishes and its last successful refresh entity keeps the
  *restored* time; a restart is never shown as a successful refresh. Yesterday's
  cache is never used as a current price.
- If there is **no** usable cache and the first request of **every** selected
  data source fails, setup does not invent prices: Home Assistant shows the
  entry as failing to set up and retries (or asks for re-authentication when the
  ENTSO-E token was rejected). When at least one data source works, the entry
  loads and the others retry on their own.
- An unreadable or corrupt cache is discarded and German Electricity Prices fetches fresh data,
  logging a warning ("Ignoring invalid cached prices; refetching"). If the
  fetch succeeds, `error_category` stays empty. `error_category` shows
  `storage` only while the cache cannot be saved.

## Automation example

This automation runs when tomorrow's complete schedule becomes known. It calls
the action with a response variable, only continues for a `complete` schedule
and reports what happened otherwise. It finds the cheapest interval and
notifies you; it does not switch any device, so replace the notification with
your own steps.

```yaml
alias: German Electricity Prices - cheapest slot tomorrow
description: Notify the cheapest interval once tomorrow's prices are complete.
triggers:
  - trigger: state
    entity_id: binary_sensor.german_electricity_prices_tomorrow_data_available
    to: "on"
actions:
  - action: german_electricity_prices.get_prices
    data:
      config_entry_id: "{{ config_entry_id('sensor.german_electricity_prices_current_price') }}"
      day: tomorrow
    response_variable: tomorrow
    continue_on_error: true
  - choose:
      - alias: Complete schedule with intervals
        conditions:
          - condition: template
            value_template: >-
              {{ tomorrow is defined
                 and tomorrow.status == 'complete'
                 and tomorrow.intervals | count > 0 }}
        sequence:
          - variables:
              cheapest: "{{ (tomorrow.intervals | sort(attribute='price') | first) }}"
          - action: persistent_notification.create
            data:
              title: Cheapest slot tomorrow
              message: >-
                {{ tomorrow.delivery_date }} starts cheapest at
                {{ as_timestamp(cheapest.start) | timestamp_custom('%H:%M', true) }}
                ({{ cheapest.price }} {{ tomorrow.unit }}, from
                {{ cheapest.data_source }}).
                Refresh status:
                {% for source in tomorrow.data_sources -%}
                {{ source.data_source }} {{ source.refresh_status }}{{ ', ' if not loop.last }}
                {%- endfor %}.
    default:
      - action: persistent_notification.create
        data:
          title: Tomorrow's prices not usable
          message: >-
            {% if tomorrow is defined %}
            Schedule status {{ tomorrow.status }}, failing sources:
            {{ tomorrow.data_sources
               | rejectattr('refresh_status', 'eq', 'ok')
               | map(attribute='data_source') | join(', ') or 'none' }}.
            {% else %}
            The action failed, for example because no verified prices are
            cached for tomorrow.
            {% endif %}
            No automatic action was scheduled.
```

Notes:

- `config_entry_id('sensor.german_electricity_prices_current_price')` looks up the entry that owns the
  sensor. Alternatively select the entry in the visual editor and switch to
  YAML to see its ID.
- `continue_on_error: true` lets the automation reach its own failure handling
  when the action raises an error; `tomorrow is defined` guards against that.
- Nothing here treats an unavailable price as zero. When you build your own
  logic, test `status == 'complete'` before reading `intervals`, and decide
  explicitly what to do for `partial`, `no_data` or a source whose
  `refresh_status` is `error`. To also require that every source is up to date,
  add `tomorrow.data_sources | rejectattr('refresh_status', 'eq', 'ok') | list | count == 0`
  to the condition.
- Interval timestamps are UTC; convert them (as above) for local display, and
  remember that Berlin "tomorrow" is not necessarily your local tomorrow.
- `price` is the dynamic tariff, so the cheapest slot above is the cheapest
  including your surcharges. Use `day_ahead_price` to rank by the wholesale
  price instead.

## Price chart with ApexCharts

The [apexcharts-card](https://github.com/RomRider/apexcharts-card) draws a
stacked chart of today's and tomorrow's price schedule from the `prices`
attribute of the price horizon sensor: the day-ahead price and all surcharges
are stacked as stepped areas, and the dynamic tariff is drawn as a line on top.
It shows the cached schedule, not a forecast.

![Chart generated by get_chart_card: day-ahead price, Grid fees and VAT stacked under the dynamic tariff line](docs/2026-12-19-german-multi-source-prices/screenshots/17-generated-chart-card.png)

*The card from the [`get_chart_card` action](#the-german_electricity_pricesget_chart_card-action)
with live prices and two example surcharges, rendered with apexcharts-card v3.2.0.*

Prerequisites:

- apexcharts-card **v3.0.0 or later** installed through HACS (rendered with
  v3.2.0). Other charting cards are not supported.
- The `sensor.german_electricity_prices_price_horizon` and `sensor.german_electricity_prices_current_price`
  entities enabled, with the default entity IDs (see [Entities](#entities)).

To add it, edit a dashboard, add a **Manual** card and paste the YAML below.
It is also available as
[`examples/apexcharts-price-chart.yaml`](examples/apexcharts-price-chart.yaml).
If your entity IDs differ, replace `sensor.german_electricity_prices_current_price` and
`sensor.german_electricity_prices_price_horizon` in the `entity:` lines.

```yaml
type: custom:apexcharts-card
header:
  show: true
  title: German Electricity Prices
  show_states: true
  colorize_states: true
stacked: true
graph_span: 48h
span:
  start: day
update_interval: 5min
now:
  show: true
  label: Now
yaxis:
  - id: price
    min: |
      [[[
        const tops = [0];
        for (const p of states['sensor.german_electricity_prices_price_horizon']?.attributes.prices ?? []) {
          tops.push(p.day_ahead_price * 100, p.price * 100);
        }
        const m = Math.min(...tops);
        const s = 10 ** Math.floor(Math.log10(Math.abs(m) || 1));
        return Math.floor(m / s) * s;
      ]]]
    max: |
      [[[
        const tops = [0];
        for (const p of states['sensor.german_electricity_prices_price_horizon']?.attributes.prices ?? []) {
          tops.push(p.day_ahead_price * 100, p.price * 100);
        }
        const m = Math.max(...tops);
        const s = 10 ** Math.floor(Math.log10(Math.abs(m) || 1));
        return Math.ceil(m / s) * s;
      ]]]
apex_config:
  legend:
    show: true
series:
  - entity: sensor.german_electricity_prices_current_price
    name: Current price
    type: line
    float_precision: 2
    unit: ct/kWh
    transform: return x * 100;
    show:
      in_chart: false
      legend_value: false
  - entity: sensor.german_electricity_prices_price_horizon
    name: Day-ahead price
    type: area
    curve: stepline
    stroke_width: 0
    color: "#03a9f4"
    color_threshold:
      - value: 0
        color: "#e53935"
        opacity: 1
      - value: 0
        color: "#03a9f4"
        opacity: 1
    float_precision: 2
    unit: ct/kWh
    show:
      in_header: false
      legend_value: false
    data_generator: |
      return (entity.attributes.prices || []).flatMap((p, i, a) => [[new Date(p.start).getTime(), p.day_ahead_price * 100], ...(a[i + 1]?.start === p.end ? [] : [[new Date(p.end).getTime(), null]])]);
  - entity: sensor.german_electricity_prices_price_horizon
    name: All surcharges
    type: area
    curve: stepline
    stroke_width: 0
    color: "#ffb74d"
    color_threshold:
      - value: 0
        color: "#ffb74d"
        opacity: 1
    float_precision: 2
    unit: ct/kWh
    show:
      in_header: false
      legend_value: false
    data_generator: |
      return (entity.attributes.prices || []).flatMap((p, i, a) => [[new Date(p.start).getTime(), (p.price - p.day_ahead_price) * 100], ...(a[i + 1]?.start === p.end ? [] : [[new Date(p.end).getTime(), null]])]);
  - entity: sensor.german_electricity_prices_price_horizon
    name: Dynamic tariff
    type: line
    curve: stepline
    stroke_width: 2
    color: "#212121"
    float_precision: 2
    unit: ct/kWh
    show:
      in_header: false
      legend_value: false
    data_generator: |
      return (entity.attributes.prices || []).flatMap((p, i, a) => [[new Date(p.start).getTime(), p.price * 100], ...(a[i + 1]?.start === p.end ? [] : [[new Date(p.end).getTime(), null]])]);
```

The chart starts at the beginning of today and spans 48 hours, marks the
current time, shows the current price (the dynamic tariff) in the header, and
draws negative day-ahead prices in red, all in ct/kWh. The blue area is the
day-ahead price, the orange area the sum of all surcharges, and the black line
the dynamic tariff. The orange area is stacked on the day-ahead price and
always ends on the line, so it never reaches above it. With no surcharges the
orange area is empty and the line follows the blue area.

- **One area per surcharge.** To show each surcharge on its own, use the
  [`get_chart_card` action](#the-german_electricity_pricesget_chart_card-action),
  which generates this card with one area per configured surcharge. To do it
  by hand, replace the "All surcharges" series by one area series per
  surcharge, in the order they are applied. Each reads its amount by name from
  the `surcharges` mapping of the record:

  ```js
  p.surcharges["Name"] * 100
  ```

  The complete `data_generator` of such a series is
  `return (entity.attributes.prices || []).flatMap((p, i, a) => [[new Date(p.start).getTime(), (p.surcharges["Name"] ?? 0) * 100], ...(a[i + 1]?.start === p.end ? [] : [[new Date(p.end).getTime(), null]])]);`.
  Use the surcharge's name exactly as you entered it, and escape quotes and
  backslashes in it for JavaScript.
- **Negative amounts.** The parts are stacked in order, each on the sum of
  the ones before it whatever its sign, so the stack always ends on the line.
  A negative day-ahead price is drawn below the axis in red, on top of the
  surcharges that make up for it. This is why the series are areas:
  apexcharts-card stacks negative columns apart from the positive ones, so the
  surcharges would start at zero and reach above the line.
- **Axis height.** apexcharts-card sizes a stacked Y axis for the sum of all
  series, which counts the dynamic tariff line on top of the areas it already
  equals, and stacks negative values apart. The card therefore sets the `min`
  and `max` of its `yaxis` from the stacked prices themselves, rounded outwards
  to a whole step, so the axis follows the prices shown, including negative
  ones.

- **EUR/kWh instead of ct/kWh.** The chart shows ct/kWh because the `prices`
  attribute and the sensors are in EUR/kWh and the card multiplies by 100. To
  show EUR/kWh, remove `* 100` in each `data_generator`, delete the first
  series' `transform:` line, set `unit: EUR/kWh` on all series and use
  `float_precision: 3`.
- **Time zones.** The chart's day boundaries follow your **browser's** time
  zone, while delivery days are Berlin days. In another time zone the chart
  does not start at a delivery day's start.
- **Gaps.** Intervals that are not cached are left empty, never drawn as
  zero or bridged. With no cached prices at all the card shows apexcharts-card's
  "Loading..." placeholder.

## Long-term statistics

The recorder keeps the 15-minute detail of `sensor.german_electricity_prices_current_price`
only for its purge window (10 days by default). Because that sensor has the state
class `measurement`, Home Assistant also compiles **long-term statistics**
for it: the hourly mean, minimum and maximum, which are kept indefinitely. The
other price sensors have no state class and therefore no long-term statistics.

To compare past prices with your consumption beyond the purge window, use the
[statistics graph card](https://www.home-assistant.io/dashboards/statistics-graph/)
with this sensor, or pick it as the **entity with current price** in the
[Energy dashboard](https://www.home-assistant.io/docs/energy/electricity-grid/).

**Energy dashboard.** The current price sensor reports the dynamic tariff, so
it **includes your surcharges**: the cost the dashboard calculates is your
consumption times the price you pay, not the wholesale price. Without
surcharges the sensor is the day-ahead price, as before. Statistics already
recorded keep the value they had when they were recorded; changing your
surcharges does not rewrite them.

## Troubleshooting

The refresh status entity of a data source, for example
`sensor.german_electricity_prices_entso_e_refresh_status`, and its
`error_category` attribute tell you which of the following applies to that
source. Messages never contain your token or raw responses of a data source.

| Symptom or `error_category` | Meaning | What to do |
| --- | --- | --- |
| Tomorrow sensor off, `status: no_data`, or the action reports nothing cached for tomorrow | Tomorrow is not published yet, or only partly. This is **not** a failure. | Wait. SDAC prices normally appear shortly after 13:00 Berlin time, occasionally later. German Electricity Prices keeps polling. |
| `authentication` | ENTSO-E rejected the token (revoked, wrong, or API access not yet granted). | Complete the re-authentication prompt with a valid token; check your ENTSO-E account. Known prices are still used until their intervals end. |
| `rate_limit` | ENTSO-E is limiting requests for your token, or SMARD or Energy-Charts for your address (Energy-Charts allows 2 requests per minute). | Nothing; German Electricity Prices waits for the delay the source gives. Stop other tools that share the token or address. |
| `communication` / `server` | The data source or the network is unreachable or errored. | Nothing; retries back off up to an hour. Cached prices keep working. |
| `invalid_data` | The data source returned a document German Electricity Prices cannot interpret safely. | Retried hourly. If it persists, open an issue with the category (not the data). |
| `ambiguous_data` | The response contained conflicting prices for the same interval. They are never merged or averaged, so the affected day is not used. | Retried hourly. Open an issue if it persists. |
| `request_rejected` | The data source rejected the request itself. | Retried hourly. Open an issue if it persists. |
| `storage` | The price cache could not be saved. | Check disk space and Home Assistant's logs. Prices stay available in memory; a restart before it recovers may lose offline coverage. |
| Setup shows "failed to set up, retrying" | No usable cache and the first request of every selected data source failed. | Fix the cause above (connection, token); Home Assistant retries automatically. |
| Config-flow error "security token was rejected" | Token invalid, or API access not granted. | Check the token and your ENTSO-E API access. |
| Price sensors unavailable | No known interval of any selected source covers now (for a source's own price sensor: none of that source). Prices are never carried forward or zeroed. | Check the refresh status entities and wait for recovery. |
| Setup shows "The stored surcharges are invalid" | The surcharge options in the entry are damaged, for example after editing the storage by hand. Nothing is requested and no price is shown. | If the entry offers **Configure**, enter the surcharges again under **Surcharges**; the form starts from an empty list when the stored ones cannot be read. Otherwise delete the entry and set it up again. |
| Surcharge preview says "No current price is known yet." | No cached interval covers the present instant. | Check the refresh status entities. You can still save the list. |

Enable debug logging for `custom_components.german_electricity_prices` when reporting a
problem, and review logs before attaching them: the integration does not log the
token, but you should confirm.

## Data sources and licensing

German Electricity Prices only retrieves the prices; it does not own them. Each
data source has its own terms, and by selecting a source (and, for ENTSO-E, by
creating an account and token) **you** accept them. Nothing here is legal
advice.

| Data source | Publisher | Terms and license |
| --- | --- | --- |
| ENTSO-E | ENTSO-E Transparency Platform ([transparency.entsoe.eu](https://transparency.entsoe.eu/)), data item [Energy Prices, Article 12.1.D](https://transparencyplatform.zendesk.com/hc/en-us/articles/16647234190100-Energy-Prices-12-1-D) of Regulation (EU) No 543/2013 | [Terms of Use](https://transparencyplatform.zendesk.com/hc/en-us/articles/40921911218961-Legal-Terms-and-Conditions). Day-ahead prices are **not** on ENTSO-E's [list of data available for free re-use](https://transparencyplatform.zendesk.com/hc/article_attachments/40921869379729) under CC-BY 4.0, so rights may rest with the primary owners of the data, and the Terms of Use require their prior agreement for any use that could infringe those rights. |
| SMARD | Bundesnetzagentur, [SMARD.de](https://www.smard.de/) | [Data use](https://www.smard.de/en/datennutzung) ([German](https://www.smard.de/home/datennutzung)): the market data is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), credited as "Bundesnetzagentur \| SMARD.de". **SMARD states that it is currently examining the licensing of wholesale prices in the [HEDWIG determination proceedings](https://www.bundesnetzagentur.de/1067894) and aims for a new concept for the use of the data, so the licensing of these prices is under review.** |
| Energy-Charts | Fraunhofer ISE, [Energy-Charts](https://www.energy-charts.info/) | The [Energy-Charts API](https://api.energy-charts.info/) documents the DE-LU prices as licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) from "Bundesnetzagentur \| SMARD.de" and published without changes. They are SMARD's data, so SMARD's review of the licensing of wholesale prices may concern them as well. |

Check each source's terms again before you rely on the data beyond your own
home. Keep the review of SMARD's licensing in mind if you show or share prices
outside Home Assistant.

- **Attribution.** Every entity carries the attribution of its data source:
  - ENTSO-E: "Data: ENTSO-E Transparency Platform"
  - SMARD: "Data: Bundesnetzagentur | SMARD.de, CC BY 4.0"
  - Energy-Charts: "Data: Energy-Charts.info (Fraunhofer ISE), Bundesnetzagentur
    | SMARD.de, CC BY 4.0"

  The combined entities list the attributions of all selected data sources,
  separated by semicolons. If you show or share these values elsewhere, name
  the same sources. CC BY 4.0 allows sharing and adapting with appropriate
  credit; the German Electricity Prices changes below are such adaptations.
- **Changes made by German Electricity Prices.** German Electricity Prices changes or adds to the published
  data only as follows:
  - converts them from EUR/MWh to EUR/kWh (divides by 1000);
  - combines the sources into the combined price schedule by source priority;
  - selects the price for the current and next interval;
  - adds the surcharges you configure to calculate the dynamic tariff, and
    rounds the reported prices to 6 decimal places;
  - calculates daily minimum, maximum and duration-weighted average values
    from the dynamic tariffs, which the data sources do not publish.

  The cache holds the unchanged day-ahead prices of each source. German
  Electricity Prices never resamples, clamps or fills in missing intervals, and
  never merges conflicting data.
- **Not affiliated, no endorsement.** German Electricity Prices is an independent open-source
  project. It is **not** affiliated with, sponsored by, endorsed by or
  supported by ENTSO-E, its member transmission system operators, the
  Bundesnetzagentur, Fraunhofer ISE, the power exchanges or other primary
  owners of the data, or Home Assistant. Their
  names are used only to identify the source of the data. "ENTSO-E", "SMARD",
  "Energy-Charts" and related names and logos belong to their owners. Do not
  contact them for support with German Electricity Prices; [open an issue](https://github.com/ThomasPiskol/ha-german-electricity-prices/issues)
  here instead.
- **No warranty on the data.** The publishers do not guarantee the data's
  accuracy, completeness or timeliness (SMARD excludes liability for it
  explicitly), and neither does German Electricity Prices. You use the data
  at your own risk and under your own responsibility. Do not rely on it for
  billing, trading or safety-relevant decisions. The three sources carry the
  same SDAC result, so a fallback protects against outages and publication
  delays, not against wrong prices.
- **Redistribution.** Do not republish, redistribute or resell the data except as
  each source's terms allow. For ENTSO-E that needs the agreement of the
  primary data owners.
- **Fair, automated access only through the APIs.** German Electricity Prices
  uses only the machine-to-machine interfaces, never the websites:
  ENTSO-E's API (`https://web-api.tp.entsoe.eu/api`), SMARD's chart data files
  (`https://www.smard.de/app/chart_data/`) and the Energy-Charts API
  (`https://api.energy-charts.info/price`). It polls sparingly (see
  [Refresh, cache and offline restarts](#refresh-cache-and-offline-restarts)),
  stays within Energy-Charts' limit of 2 requests per minute and waits for the
  delay a source gives when it rate-limits requests.
- **No relay.** There is no project-hosted server. Each installation talks to
  the data sources directly; the only local copy is the bounded cache in your
  own Home Assistant storage.
- **Credentials.** Only ENTSO-E needs one. The token is stored in the config
  entry of your Home Assistant installation. Never publish or share it. This
  repository contains no credentials and no captured price data; its tests use
  synthetic documents.

## Contributing

Bug reports and pull requests are welcome. Report problems in the
[issue tracker](https://github.com/ThomasPiskol/ha-german-electricity-prices/issues)
with the `error_category` and debug logs (see [Troubleshooting](#troubleshooting)),
never your token or captured price data. [CONTRIBUTING.md](CONTRIBUTING.md)
covers the development setup, tests and how to handle the ENTSO-E token
during development. Report security vulnerabilities privately as described in
[SECURITY.md](SECURITY.md), not in a public issue.

## Project documents

- [Epic plan, tickets and integration record](docs/2026-12-06-entsoe-day-ahead-prices/tickets.md)
- [Approved user stories](docs/2026-12-06-entsoe-day-ahead-prices/user-stories.md)
- [Upstream research and evidence](docs/2026-12-06-entsoe-day-ahead-prices/research.md)
- [Price unit research (EUR/kWh vs ct/kWh)](docs/2026-12-13-price-unit-research/research.md)
- [Dynamic tariff epic: user stories, research and tickets](docs/2026-12-13-dynamic-tariff/tickets.md)
- [Decision record: price entities report the dynamic tariff](docs/adr/0007-price-entities-report-the-dynamic-tariff.md)
- [Decision record: entity IDs follow the system language](docs/adr/0008-entity-ids-follow-system-language.md)
- [Decision record: rename to German Electricity Prices](docs/adr/0009-rename-to-german-electricity-prices.md)
- [Decision record: SDAC only](docs/adr/0010-sdac-only.md)
- [German multi-source prices epic: user stories, tasks and demo](docs/2026-12-19-german-multi-source-prices/tasks.md)
- [Demo of the German multi-source prices epic, with screenshots](docs/2026-12-19-german-multi-source-prices/demo.md)
- [Decision record: combine data sources per instant by source priority](docs/adr/0011-combine-sources-per-instant-by-source-priority.md)
- [Changelog](CHANGELOG.md)
- [Glossary](docs/GLOSSARY.md) and [decision records](docs/adr/)

## License

The German Electricity Prices source code is licensed under the [MIT License](LICENSE). That
licence covers the code only, not the price data it retrieves; see
[Data sources and licensing](#data-sources-and-licensing).
