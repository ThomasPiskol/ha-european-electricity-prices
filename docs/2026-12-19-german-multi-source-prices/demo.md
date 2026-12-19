# German multi-source prices demo

Repeatable operator demonstration of the `german-multi-source-prices` epic
(US-01 to US-10) against a **disposable** Home Assistant instance with the real
SMARD, Energy-Charts and ENTSO-E APIs. Nothing here touches your development
`config/` or an existing installation. The recorded run is at the end.

- **Starting revision of the epic:** `b4cae37ca334de25ff6df4d9567fe80aa4ce3917`.
- **Revision demonstrated:** `1aef917` on `task/german-multi-source-prices/demo`,
  the epic code after the final review plus the demo helpers (see
  [Recorded run](#recorded-run)).
- Evidence per task is in [reports/](reports/); the final review is
  [code-review.md](code-review.md).

## Prerequisites

- A checkout of this repository at the revision to test (`git rev-parse HEAD`),
  and the devcontainer environment (Home Assistant **2026.10.4**) with `curl`.
  The first start of a fresh Home Assistant may install core requirements; if
  the first step hangs, stop and start Home Assistant once more.
- Outbound HTTPS to `web-api.tp.entsoe.eu`, `www.smard.de` and
  `api.energy-charts.info`, and a free port 8123.
  ENTSO-E often needs 15 to 30 seconds to answer, so allow long timeouts.
  Energy-Charts allows 2 requests per minute: do not hurry the steps, and wait a
  minute if a step reports `rate_limit` or a refresh `error`.
- `ENTSOE_SECURITY_TOKEN` (see the [README](../../README.md#get-an-entso-e-token)).
  Never print or paste it. Every check below that has to prove token safety
  uses `grep -qF` and prints only `clean`.
- A browser at `http://localhost:8123` is **not** needed to run the steps: the
  REST helper `scripts/demo-drive` makes the calls the dialogs make. To
  reproduce the [screenshots](#screenshots) you need one, and the capture
  method in [docs/agents/demo-screenshots.md](../agents/demo-screenshots.md).

What the live data looks like decides some expected values. The recorded run
was on Saturday 2026-12-19 afternoon, when ENTSO-E and SMARD had **not**
published today's prices (a publisher gap, see the
[T-11 report](reports/T-11-document-and-live-check.md)) but Energy-Charts had,
and all three had tomorrow. Where a step depends on that, it says what to expect
in both situations.

## Values defined once

```bash
export REPO=/workspaces/ha-grid-price             # your checkout at the revision to test
export DEMO=/tmp/gep-demo
export GEP_DEMO_DIR="$DEMO"                       # state of scripts/demo-drive
export GEP_DEMO_OFFLINE_FLAG="$DEMO/offline"      # see Step 7 and Step 8
cd "$REPO"
test -n "$ENTSOE_SECURITY_TOKEN" && echo "token present"
```

Every step assumes these variables and that you are in `$REPO`. Define the
helpers once. `start_hass` starts Home Assistant with the outage switch
available and appends to one log for the whole demo; `stop_hass` stops it
(use the numeric PID from `ps -eo pid,args | grep "[b]in/hass --config /tmp/gep-demo"`
if your shell forbids substitution in `kill`); `settle` waits for the reload
that follows a change in **Configure**:

```bash
start_hass() {
  (cd "$DEMO" && PYTHONPATH="$REPO/scripts/demo-offline" setsid hass --config "$DEMO/config" \
     >> "$DEMO/hass.log" 2>&1 < /dev/null &)
  until [ "$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8123/api/)" = 401 ]; do sleep 2; done
  sleep 25
}
stop_hass() { kill "$(ps -eo pid,args | grep '[b]in/hass --config /tmp/gep-demo' | awk '{print $1}' | head -1)"; sleep 12; }
settle() { sleep 20; }
d() { python scripts/demo-drive "$@"; }
```

`d` is short for `scripts/demo-drive`. Its commands: `onboard`, `setup-form`,
`setup [sources]`, `bad-token`, `options-menu`, `options-sources <sources> [bad]`,
`options-priority <source> <position>`, `add-surcharge <kind> <name> <value>`,
`files`, `states`, `attributions`,
`prices <day> [source]`, `chart-card`, `reload`, `remove`. Sources are a comma
list of `entsoe`, `smard`, `energy_charts`. The token is read from the
environment and is never printed.

## Step 0 - Start a clean instance

```bash
rm -rf "$DEMO" && mkdir -p "$DEMO/config"
ln -s "$REPO/custom_components" "$DEMO/config/custom_components"
printf 'logger:\n  default: info\n  logs:\n    custom_components.german_electricity_prices: debug\nrecorder:\nhistory:\nlogbook:\n' > "$DEMO/config/configuration.yaml"
start_hass
d onboard
```

Expected: `onboarded`.

## Step 1 - Identity (US-01)

```bash
grep -E '"(domain|name)"' custom_components/german_electricity_prices/manifest.json
grep -c german_electricity_prices "$DEMO/hass.log"
grep -ciE 'european_electricity_prices|grid_price' "$DEMO/hass.log"
```

Expected: `"domain": "german_electricity_prices"` and `"name": "German
Electricity Prices"`; the log mentions the new domain (the usual "not tested by
Home Assistant" warning) and the last command prints `0`. The device and entity
IDs follow in Steps 2 and 3.

## Step 2 - Setup without a token (US-02, US-03)

```bash
d setup-form
d setup ""
d setup smard,energy_charts
sleep 10
d files
d setup smard
d options-menu
```

Expected:

1. `setup-form`: one field, `data_sources`, a multi-select with options
   `['entsoe', 'smard', 'energy_charts']`, all preselected. There is **no
   auction field** (US-02).
2. `setup ""` (nothing selected): `type=form step_id=user
   errors={'data_sources': 'no_data_source'}`; no entry is created.
3. `setup smard,energy_charts`: `type=create_entry title=German Electricity
   Prices` at once, with **no token step**, so no ENTSO-E request.
4. `files`: `source_priority=['smard', 'energy_charts'] token_stored=False
   options_keys=[]` and one cache file per source (`cache=energy_charts`,
   `cache=smard`). The ENTSO-E token is not asked for and not stored (US-03 AC3).
5. A second `setup`: `type=abort reason=already_configured`.
6. `options-menu`: `menu=['data_sources', 'source_priority', 'add_surcharge']`.
   There is no **Auction** entry (US-02 AC1); *Data sources* and *Source
   priority* come before the surcharge entries (US-04 AC1).

An entry without ENTSO-E is never asked to re-authenticate (US-03 AC4); that
path cannot be started through the REST API (Home Assistant starts it itself
when ENTSO-E rejects a token), so it is covered by the tests:

```bash
python -m pytest -q tests/test_config_flow.py -k "reauth"
```

Expected: all selected tests pass, among them the abort `reauth_not_applicable`
for an entry without ENTSO-E.

## Step 3 - Per-source and combined entities (US-07, US-08)

```bash
d states
d attributions
```

Expected (names are the English defaults; all share the device "German
Electricity Prices"):

- **Combined**, no source in the name: `sensor.german_electricity_prices_current_price`,
  `..._next_price`, `..._minimum_price_today`, `..._maximum_price_today`,
  `..._average_price_today`, `..._price_horizon`, and
  `binary_sensor.german_electricity_prices_tomorrow_data_available`. There is
  **no** combined refresh status or last successful refresh.
- **Per source** for SMARD and Energy-Charts: `sensor.german_electricity_prices_smard_current_price`
  ("SMARD current price"), `..._smard_price_horizon`, `..._smard_refresh_status`
  (`ok`), `..._smard_last_successful_refresh`, and the same four with
  `energy_charts`.
- The fourth column of `states` is the `data_source` attribute. It is set on
  the combined current and next price only. On the recorded day SMARD has no
  interval for today, so `sensor.german_electricity_prices_smard_current_price`
  is `unavailable` while Energy-Charts' is a number, and the **combined current
  price equals Energy-Charts' with `data_source` = `energy_charts`** (US-08
  AC4). If SMARD has today, the combined price and `data_source` are SMARD's
  (the first source in the priority that holds the present instant).
- The tomorrow-data sensor is `on` once the combined schedule covers tomorrow.
- `attributions`: each per-source entity carries only its source's text
  (`Data: Bundesnetzagentur | SMARD.de, CC BY 4.0`, or `Data: Energy-Charts.info
  (Fraunhofer ISE), Bundesnetzagentur | SMARD.de, CC BY 4.0`); each combined
  entity lists those of **all selected sources** joined by `; `.
- All prices are EUR/kWh. With no surcharges they equal the day-ahead price.

## Step 4 - Add ENTSO-E with a token in Configure (US-03, US-04)

```bash
d options-sources smard,energy_charts,entsoe bad
d files
d options-sources smard,energy_charts,entsoe      # real token, 15 to 30 s
settle
d files
d states | grep entso_e
d attributions | grep -E "entso_e_current_price"
```

Expected:

1. With an invalid token: `type=form step_id=token errors={'base': 'auth'}`
   and `files` is unchanged (`token_stored=False`): nothing is stored until the
   token is valid.
2. With the real token: `type=create_entry`; `files` shows
   `source_priority=['smard', 'energy_charts', 'entsoe'] token_stored=True` (an
   added source ranks **last**) and a third cache file `cache=entsoe`.
3. The four ENTSO-E entities exist (`..._entso_e_current_price`, `..._price_horizon`,
   `..._refresh_status` = `ok`, `..._last_successful_refresh`). On the recorded
   day the ENTSO-E current price is `unavailable` (no interval for today).
4. The ENTSO-E attribution reads `Data: ENTSO-E Transparency Platform`.

## Step 5 - Combination by source priority (US-04 AC4, US-08)

The priority is now SMARD > Energy-Charts > ENTSO-E. Look at tomorrow, which
all three sources hold, so the choice shows:

```bash
d prices tomorrow | grep intervals_by
d options-priority entsoe 1
settle
d files | head -1
d prices tomorrow | grep intervals_by
d options-priority energy_charts 1
settle
d files | head -1
d prices tomorrow | grep intervals_by
d states | grep -E "german_electricity_prices_(current|next)_price"
```

Expected:

1. SMARD first: `intervals_by_data_source={'smard': 96}`.
2. `options-priority` prints the dropdown (`['1. SMARD', '2. Energy-Charts', '3. ENTSO-E']`)
   and `type=create_entry`. After moving ENTSO-E to position 1,
   `source_priority=['entsoe', 'smard', 'energy_charts']` (the default order)
   and every interval of tomorrow is `{'entsoe': 96}`.
3. After moving Energy-Charts to position 1: `source_priority=['energy_charts',
   'entsoe', 'smard']` and `{'energy_charts': 96}`. The combination **follows
   the new priority**, and the entry reloads without a restart.
4. The combined current price: on the recorded day only Energy-Charts holds
   today, so its `data_source` stays `energy_charts` whatever the order (a gap
   is filled by the next source in the priority, never shown as `0`).
   Step 8 shows the switch of the **current** price deterministically.

## Step 6 - Services and the chart card (US-09)

```bash
d prices today
d prices today smard
d prices today energy_charts
d chart-card
```

Expected:

- `prices today` (default): `status=complete` for the combination (`zone=DE_LU`,
  `unit=EUR/kWh`, `intervals=96`); one `source=` line **per source** in priority
  order with `refresh_status`, `error_category` and `last_successful_refresh`
  (the `data_sources` health); and `intervals_by_data_source` counts the
  `data_source` field of each interval. On the recorded day:
  `{'energy_charts': 96}`.
- `prices today smard` (a selected source): only SMARD's health line, and the
  source's **own** schedule: `status=no_data intervals=0` on the recorded day.
  `prices today energy_charts`: 96 intervals whose counter shows
  `(none: own schedule)`, because a source's own intervals carry no `data_source`.
- `chart-card`: the generated card is an `apexcharts-card` that reads the
  **combined** `sensor.german_electricity_prices_current_price` and
  `sensor.german_electricity_prices_price_horizon` (and no per-source entity),
  with series "Day-ahead price" and "Dynamic tariff".

### Render the chart cards (US-09)

This sub-step needs a browser and the latest
[apexcharts-card](https://github.com/RomRider/apexcharts-card) (v3.2.0 when
recorded). It uses a dashboard in YAML mode on the disposable instance, so
nothing is installed through HACS:

```bash
gh release download -R RomRider/apexcharts-card -p apexcharts-card.js -D "$DEMO/config/www"
cp examples/apexcharts-price-chart.yaml "$DEMO/config/card.yaml"
d add-surcharge fixed "Grid fees" 8.5
d add-surcharge percent_of_subtotal "VAT" 19
```

Add these to `$DEMO/config/configuration.yaml` before the first start (and
restart if Home Assistant is already running):

```yaml
lovelace:
  mode: yaml
  resources:
    - url: /local/apexcharts-card.js
      type: module
```

and create `$DEMO/config/ui-lovelace.yaml` with one view per card; for the
generated card save the `card` string that `get_chart_card` returns as
`$DEMO/config/card2.yaml`:

```yaml
title: Demo
views:
  - title: Prices
    path: prices
    cards:
      - !include card.yaml
  - title: Generated
    path: generated
    cards:
      - !include card2.yaml
```

Open `http://localhost:8123/lovelace/prices` and `/lovelace/generated`.
Expected: both cards render, titled "German Electricity Prices", with the
current dynamic tariff in the header (30.51 ct/kWh on the recorded run, the
same as `sensor.german_electricity_prices_current_price` times 100), a "Now"
marker, today's and tomorrow's prices, and the dynamic tariff as a line on top
of the stacked areas. The example card has "Day-ahead price" and "All
surcharges"; the generated card has one area per surcharge ("Grid fees",
"VAT"). Screenshots 16 and 17 show them. Home Assistant may ask you to
confirm the HTTP port when it runs behind the screenshot proxy; confirm.

## Step 7 - One source down, the others healthy (US-07, shared requirements)

Block **only** Energy-Charts' host (it supplies today's combined price on the
recorded day) and make Home Assistant ask again:

```bash
d prices today | grep -E "source="
echo api.energy-charts.info > "$GEP_DEMO_OFFLINE_FLAG"
d reload
settle
d states | grep -E "german_electricity_prices_(current|next)_price|refresh_status|last_successful"
d prices today | grep -E "source=|intervals_by"
```

Expected: `energy_charts_refresh_status` is `error` with `error_category`
`communication`, while the SMARD and ENTSO-E refresh status stay `ok` and the
combined current and next price are **unchanged and available**, because the
combination uses Energy-Charts' known (cached) intervals whatever its health
(ADR-0001, US-08). `prices today` shows the same health: one `error` line, two
`ok` lines, and the intervals are still served from Energy-Charts' cache.
(If you picked another source with the same command, that source is the one in
`error`.) Then recover:

```bash
rm "$GEP_DEMO_OFFLINE_FLAG"
sleep 75
d states | grep -E "energy_charts_(refresh|last)"
```

Expected: `energy_charts_refresh_status` is `ok` again with a new
`last_successful_refresh`, **without** reloading: the failed source retried by
itself after its one-minute backoff, and nothing else was disturbed.

The outage switch (`scripts/demo-offline/sitecustomize.py`, on `PYTHONPATH`
from `start_hass`) fails outbound HTTPS to the hosts listed in the flag file;
an **empty** flag file fails every host (used in Step 8).

## Step 8 - The combined price follows the priority whatever the health (US-08, US-04)

Live data rarely holds the same instant in all sources, so this step uses
**synthetic** caches (not market data) whose level differs per source: ENTSO-E
about 0.10, SMARD about 0.20, Energy-Charts about 0.30 EUR/kWh, two complete
days each. With every host blocked the sources serve their caches and report
`error`:

```bash
stop_hass
python scripts/demo-seed-cache distinct
: > "$GEP_DEMO_OFFLINE_FLAG"                      # empty file: every host fails
start_hass
d states | grep -E "_current_price|refresh_status"
for s in entsoe smard energy_charts; do
  d options-priority $s 1; settle
  d files | head -1
  d states | grep -E "german_electricity_prices_(current|next)_price"
  d prices tomorrow | grep intervals_by
done
```

Expected:

1. `seeded distinct for [...]`. After the restart all three `..._refresh_status`
   are `error` (`communication`), yet every source's own current price is
   available: about 0.08 to 0.12 (ENTSO-E), 0.18 to 0.22 (SMARD), 0.28 to 0.32
   (Energy-Charts).
2. Each priority change: `type=create_entry`; the combined current and next price
   take the value of the source at position 1 with `data_source` `entsoe`,
   `smard`, `energy_charts` in turn, and tomorrow's intervals are all from that
   source. This is the **combination rule**: the first source in the priority
   that holds the instant, **regardless of refresh health** (the reload also
   makes no request that succeeds, and the prices stay). The empty flag file
   stays in place until the cleanup, so Steps 9 to 11 run with every host
   blocked for Home Assistant; `scripts/live-check` is a separate process and
   is not affected.

## Step 9 - Remove sources (US-04 AC2, AC3)

```bash
d options-sources entsoe,energy_charts            # remove SMARD, asks for confirmation
settle
d files
d states | grep -c smard
python - <<'EOF'
import json, os
d = json.load(open(os.environ["DEMO"] + "/config/.storage/core.entity_registry"))["data"]
ids = [e["entity_id"] for e in d["entities"] if e["platform"] == "german_electricity_prices"]
print(len(ids), [i for i in ids if "smard" in i])
EOF
d prices today smard
```

Expected: `confirm placeholders={'sources': 'SMARD'}`, `type=create_entry`;
`files` shows `source_priority=['entsoe', 'energy_charts']` (or the order you
left) with only `cache=energy_charts` and `cache=entsoe`; no `smard` entity in
`states` (`0`) or in the entity registry (`15 []`: the 15 remaining entities of
the entry, none with `smard`); and the action for the
now-unselected source fails with `HTTP 400 ... This entry does not use the data
source SMARD`. Then ENTSO-E, which also deletes the stored token:

```bash
d options-sources energy_charts                   # remove ENTSO-E
settle
d files
d states | grep -c entso
grep -c security_token "$DEMO/config/.storage/core.config_entries"
d options-menu
d options-sources ""
d files
```

Expected: `confirm placeholders={'sources': 'ENTSO-E'}`;
`source_priority=['energy_charts'] token_stored=False` and only
`cache=energy_charts`; `0` ENTSO-E entities; `0` for the token in the stored
entry; the menu has no `source_priority` (it needs two sources); and removing the
last source is refused: `type=form step_id=data_sources
errors={'data_sources': 'no_data_source'}`, `files` unchanged.

## Step 10 - Live check (US-10)

```bash
python scripts/live-check | tee "$DEMO/live-check.out"
env -u ENTSOE_SECURITY_TOKEN python scripts/live-check | tee "$DEMO/live-check-notoken.out"
grep -qF "$ENTSOE_SECURITY_TOKEN" "$DEMO/live-check.out" "$DEMO/live-check-notoken.out" \
  && echo "TOKEN LEAK" || echo clean
```

Expected (about one minute each; Energy-Charts requests are 31 s apart for its
rate limit), exit code 0:

- one line per source and day: `smard`, `energy_charts` and `entsoe` for today
  and tomorrow with `status`, `intervals`, `nulls` and `resolution`. A day with
  no known interval prints `status=no_data intervals=0 nulls=all resolution=n/a`
  (today for SMARD and ENTSO-E on the recorded day); a complete day prints
  `status=complete intervals=96 nulls=0 resolution=15min`;
- with the token: ENTSO-E's `valid_check ... schedule_status=ok` and
  `invalid_check http_status=401`;
- without the token: `entsoe status=skipped reason=ENTSOE_SECURITY_TOKEN_unset
  awaiting_operator_verification`, the other two sources as above;
- `clean`: the token appears in neither output.

## Step 11 - Token safety, tests and leftovers

```bash
grep -qF "$ENTSOE_SECURITY_TOKEN" "$DEMO/hass.log" && echo "TOKEN LEAK" || echo clean
grep -c "ERROR" "$DEMO/hass.log"; grep "WARNING" "$DEMO/hass.log" | grep -v "loader\|zlib\|http.ban" | cut -c1-160
python -m ruff check . && python -m ruff format . --check && python -m pytest -q
git grep -nIi 'european_electricity_prices\|european electricity' -- . \
  ':!docs/2026-12-06-*' ':!docs/2026-12-12-*' ':!docs/2026-12-13-*' \
  ':!docs/2026-12-19-*' ':!docs/adr/0005-*' ':!docs/adr/0009-*'
```

Expected: `clean` (the debug log of the whole demo never contains the token); `0`
`ERROR` lines; the only integration warnings are `Price refresh failed
(communication)` from the outages of Steps 7 and 8; both linters clean and all
tests pass; the leftover-name search prints nothing (the epic's own documents
name the old domain on purpose, as do the historical ones and ADR-0005 and
ADR-0009).

## Cleanup

```bash
stop_hass
rm -rf "$DEMO"
```

## Findings

**No product bug was found.** Observations, none of them defects:

- An added source ranks **last** (Step 4), so after adding ENTSO-E the combined
  price still prefers SMARD until you reorder (Step 5). This is documented in
  the README and the T-09 report.
- Right after a change in **Configure** the entry reloads and the
  `refresh_status` entities can read `pending` for a moment (more so while a
  source is unreachable, because its retry backoff still applies). `settle`
  (20 s) avoids reading too early; a read during the reload can fail with HTTP
  404 or show `unavailable`.
- Home Assistant starts reauthentication itself, so Step 2 cannot show the
  `reauth_not_applicable` abort through the REST API; the tests cover it.
- Demo helper defects found and fixed while writing this demo (not product
  code): `scripts/demo-seed-cache` still wrote the removed single-file cache key
  (`german_electricity_prices.<entry id>`), so it no longer seeded anything; it
  now writes one cache per selected data source. `scripts/demo-offline` read its
  flag file with a blocking `open` in the event loop (a Home Assistant warning);
  it now uses `os.open`.

## Recorded run

Tested revision `1aef917` (code, tests and demo helpers; the commit that adds
this document changes nothing else), 2026-12-19 14:50 to 15:10 UTC, by an
implementer agent in the devcontainer with the real token (never printed), from
a clean `/tmp/gep-demo`, `REPO` being the task worktree. The recorded day is
Saturday 2026-12-19: today's prices were published by Energy-Charts only; all
three sources had tomorrow. Prices vary with the time of day; the table gives
orders of magnitude and the exact structure.

| Step | Result |
| --- | --- |
| 0 | Clean instance started on Home Assistant 2026.10.4; `onboarded`. |
| 1 | Manifest `domain` `german_electricity_prices`, `name` `German Electricity Prices`; the log names the domain once (custom-integration warning); no `european_electricity_prices` or `grid_price` in the log (`0`). |
| 2 | Setup form: single field `data_sources`, options `['entsoe', 'smard', 'energy_charts']`, all preselected, no auction. Empty selection: `errors={'data_sources': 'no_data_source'}`. SMARD + Energy-Charts: `type=create_entry title=German Electricity Prices`, no token step; `source_priority=['smard', 'energy_charts'] token_stored=False options_keys=[]`, caches `energy_charts`, `smard`. A second setup: `abort already_configured`. Options menu `['data_sources', 'source_priority', 'add_surcharge']`, no auction. `pytest -k reauth`: 4 passed. |
| 3 | Seven combined and eight per-source entities as listed. Combined current price 0.15744 EUR/kWh with `data_source` `energy_charts` while `smard_current_price` was `unavailable` (SMARD has no interval for today); both refresh statuses `ok`; tomorrow-data sensor `on`. Attributions: per source its own text, combined entities list SMARD's and Energy-Charts' joined by `; `. |
| 4 | Invalid token: `form step_id=token errors={'base': 'auth'}`, nothing stored. Real token: `create_entry` after about 15 s; `source_priority=['smard', 'energy_charts', 'entsoe'] token_stored=True`, a third cache; ENTSO-E entities present, `entso_e_refresh_status` `ok`, current price `unavailable` (no interval for today), attribution `Data: ENTSO-E Transparency Platform`. |
| 5 | Tomorrow, SMARD first: `{'smard': 96}`. ENTSO-E moved to 1: `['entsoe', 'smard', 'energy_charts']`, `{'entsoe': 96}`. Energy-Charts moved to 1: `['energy_charts', 'entsoe', 'smard']`, `{'energy_charts': 96}`. Combined current price stayed 0.15744 from `energy_charts` (only holder of today). |
| 6 | Default `get_prices today`: `status=complete`, 96 intervals, `{'energy_charts': 96}`, one health line per source in priority order (Energy-Charts, ENTSO-E, SMARD, all `ok`). `smard` selected: `status=no_data intervals=0`, one health line. `energy_charts` selected: 96 intervals, `(none: own schedule)`. Chart card: 58 lines, series on the combined `current_price` and `price_horizon` only. |
| 7 | With `api.energy-charts.info` blocked and a reload: `energy_charts_refresh_status` `error` / `communication`, last success unchanged at 15:01:32; ENTSO-E and SMARD `ok` and refreshed at 15:03:47; combined current 0.15744 and next price 0.16036 unchanged (`energy_charts`, from its cache); `get_prices` showed the same health. After removing the block and waiting 75 s: `ok`, last success 15:04:22, without a reload. |
| 8 | After the seed and restart with every host blocked: all three `refresh_status` `error`; source prices 0.08586 (ENTSO-E), 0.18586 (SMARD), 0.28586 (Energy-Charts). Priority to ENTSO-E first: combined 0.08586 / next 0.08681, `data_source` `entsoe`, tomorrow `{'entsoe': 96}`. SMARD first: 0.18586, `smard`, `{'smard': 96}`. Energy-Charts first: 0.28586, `energy_charts`, `{'energy_charts': 96}`. |
| 9 | Removing SMARD: `confirm placeholders={'sources': 'SMARD'}`; `source_priority=['energy_charts', 'entsoe']`, caches `energy_charts` and `entsoe` only; `0` SMARD entities in `states` and `15 []` entities of the integration in the registry without `smard`; `get_prices today smard`: `HTTP 400 ... This entry does not use the data source SMARD`. Removing ENTSO-E: `confirm placeholders={'sources': 'ENTSO-E'}`; `source_priority=['energy_charts'] token_stored=False`, cache `energy_charts` only, `0` ENTSO-E entities, `0` `security_token` in the stored entry, menu `['data_sources', 'add_surcharge']`; clearing the selection: `errors={'data_sources': 'no_data_source'}`, nothing changed. |
| 10 | `scripts/live-check` with the token (exit 0): SMARD today `no_data` (`nulls=all`), tomorrow `complete` 96 `15min`; Energy-Charts both days `complete` 96; ENTSO-E today `no_data`, tomorrow `complete` 96; `valid_check http_status=200 schedule_status=ok`, `invalid_check http_status=401`. Without the token (exit 0): `entsoe status=skipped reason=ENTSOE_SECURITY_TOKEN_unset awaiting_operator_verification`, the other lines as before. `grep -qF` of the token in both outputs: `clean`. |
| 11 | Token in `hass.log` (debug level, whole demo): `clean`; `0` `ERROR` lines; only warnings `Price refresh failed (communication)` during the outages; `ruff check` and `ruff format --check` clean; 418 tests passed; the leftover-name search printed nothing. |

Cleanup was run at the end: Home Assistant stopped and `/tmp/gep-demo` removed.

### Screenshots

Taken on 2026-12-19, 16:00 to 16:07 UTC, in a second, UI-driven run on a fresh
instance with the integrated browser, at the same code as above (the commits in
between change documentation, the screenshot proxy and the agent rules only).
The method is in [docs/agents/demo-screenshots.md](../agents/demo-screenshots.md).
They are stored in [screenshots/](screenshots/). Only SMARD and Energy-Charts
were set up; the ENTSO-E token step is shown with a deliberately invalid
placeholder token, and the real token was never typed into the browser. The
values differ from the table above because the prices move every 15 minutes.

| Step | Screenshot | Shows |
|---|---|---|
| 2 | [01](screenshots/01-setup-data-sources.png) | Setup form: **Data sources** multi-select, all three preselected, no auction field |
| 2 | [02](screenshots/02-setup-no-source-error.png) | Nothing selected: "Select at least one data source." |
| 2 | [03](screenshots/03-setup-created-without-token.png) | SMARD and Energy-Charts only: the entry is created with no token step (the "Name and assign" dialog follows) |
| 3 | [04](screenshots/04-integration-page.png) | Integration page: one device, 15 entities |
| 3 | [05](screenshots/05-device-entities.png) | Device with combined entities (Current price 0.17139 EUR/kWh, Tomorrow data available On) and per-source entities; "SMARD current price" Unavailable while the combined price follows Energy-Charts |
| 3 | [11](screenshots/11-current-price-attributes.png) | Combined current price attributes: `data_source: energy_charts` and the combined attribution of both sources |
| 4 | [06](screenshots/06-options-menu.png) | Options menu: **Data sources**, **Source priority**, **Add surcharge**, no auction |
| 4 | [07](screenshots/07-options-data-sources.png) | **Data sources** form with SMARD and Energy-Charts selected |
| 4 | [08](screenshots/08-options-add-entsoe-token-step.png) | Selecting ENTSO-E asks for the token |
| 4 | [09](screenshots/09-options-invalid-token-error.png) | An invalid token (masked): "The ENTSO-E security token was rejected." |
| 5 | [10](screenshots/10-options-source-priority.png) | **Source priority**: data source and position, "1 is the preferred source." |
| 7 | [12](screenshots/12-one-source-down-device.png) | Energy-Charts blocked and reloaded: its refresh status Error in the activity, SMARD refresh status OK, combined prices unchanged |
| 7 | [13](screenshots/13-one-source-down-history.png) | History: Energy-Charts refresh status turns from OK to error while SMARD stays OK and the combined price stays at 0.17139 |
| 9 | [14](screenshots/14-options-confirm-remove-source.png) | Removal confirmation for SMARD: entities and stored prices are deleted |
| 9 | [15](screenshots/15-after-removing-smard.png) | After confirming: 11 entities, no SMARD entities, the combined entities intact |
| 6 | [16](screenshots/16-example-chart-card.png) | The [example chart card](../../examples/apexcharts-price-chart.yaml) rendered with apexcharts-card v3.2.0 on live prices from Energy-Charts with two surcharges (Grid fees 8.5 ct/kWh, VAT 19 %): header 30.51 ct/kWh, "Now" marker, day-ahead and surcharge areas under the dynamic tariff line |
| 6 | [17](screenshots/17-generated-chart-card.png) | The card from `get_chart_card`: one area per surcharge ("Grid fees", "VAT") under the dynamic tariff line, same prices |
| 6 | [18](screenshots/18-readme-example-chart-card.png) | The example card alone, cropped, as used in the README: header 30.19 ct/kWh |

Screenshots 16 and 17 were taken in a third run (16:10 to 16:15 UTC) on a fresh
instance with only SMARD and Energy-Charts selected, the combined price coming
from Energy-Charts because SMARD had no data for today.

Not captured as screenshots: the services' responses (Step 6) and the live
check (Step 10) have no screen of their own; their output is in the table
above.

## Awaiting operator verification

- **German dialog texts.** The dialogs are now shown in
  [screenshots](#screenshots) in English only. The German texts are checked for
  parity and placeholders by `tests/test_translations.py`; a native-speaker
  review of them in the UI is still open.
- **Reauthentication in the UI** for an ENTSO-E token that is rejected later;
  it needs a token that can be revoked and cannot be triggered through the REST
  API. The logic is covered by tests.
- **SMARD on a Sunday after 13:00 Berlin**, when Monday's weekly file may not be
  in SMARD's index yet (T-11 open point), and live **HTTP 429** from SMARD or
  Energy-Charts and Energy-Charts null prices, none of which occurred.
