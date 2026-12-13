# ApexCharts price chart demo

Repeatable operator demonstration of US-01 (price horizon sensor), US-02
(long-term statistics) and US-03 (paste-ready card) against a **disposable**
Home Assistant instance. Nothing here touches an existing installation. The
recorded run and its results are at the end.

## Prerequisites

- A checkout of this repository at the revision to test (`git rev-parse HEAD`).
- The devcontainer environment (Home Assistant **2026.10.4**) with `curl`.
- The Home Assistant frontend package, which `scripts/setup` installs from
  `requirements_dev.txt` in the devcontainer (an older devcontainer needs
  `pip install home-assistant-frontend==20260930.5`).
- Outbound HTTPS access to `web-api.tp.entsoe.eu` and `github.com`, and a free
  port 8123.
- For the live step only: `ENTSOE_SECURITY_TOKEN` (see the
  [README](../../README.md#get-an-entso-e-token)). Never print or paste it. The
  offline steps need no token for the chart itself, but the instance is created
  with a live setup first, so the token is needed once.
- A browser that reaches `http://localhost:8123`.

## Values defined once

```bash
export REPO=/workspaces/ha-grid-price     # your checkout
export DEMO=/tmp/grid-price-demo          # disposable state, deleted in cleanup
export GP_DEMO_DIR="$DEMO"                # helper script state
export GP_DEMO_OFFLINE_FLAG="$DEMO/offline"   # while this file exists, HTTPS fails
cd "$REPO"
test -n "$ENTSOE_SECURITY_TOKEN" && echo "token present"
```

Every later step assumes these variables and that you are in `$REPO`. Define
this helper once; it stops Home Assistant, optionally seeds synthetic prices
and starts it again:

```bash
restart_hass() {   # usage: restart_hass [negative|gap]  (a scenario implies offline)
  if [ -f "$DEMO/hass.pid" ]; then
    kill "$(cat "$DEMO/hass.pid")"; sleep 10    # use the numeric PID if your shell forbids substitution
  fi
  if [ -n "$1" ]; then python scripts/demo-seed-cache "$1" && touch "$DEMO/offline"; fi
  PYTHONPATH="$REPO/scripts/demo-offline" hass --config "$DEMO/config" > "$DEMO/hass.log" 2>&1 &
  echo $! > "$DEMO/hass.pid"
  until [ "$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8123/api/)" = 401 ]; do sleep 2; done
  sleep 12
}
```

## Step 0 - Instance with the card installed (US-03 prerequisites)

```bash
rm -rf "$DEMO" && mkdir -p "$DEMO/config/www"
ln -s "$REPO/custom_components" "$DEMO/config/custom_components"
curl -sSL -o "$DEMO/config/www/apexcharts-card.js" \
  https://github.com/RomRider/apexcharts-card/releases/download/v2.5.1/apexcharts-card.js
cat > "$DEMO/config/configuration.yaml" <<'EOF'
frontend:
history:
logbook:
recorder:
logger:
  default: info
  logs:
    custom_components.grid_price: debug
lovelace:
  mode: yaml
  resources:
    - url: /local/apexcharts-card.js
      type: module
EOF
python - <<'EOF'
import os, yaml
card = yaml.safe_load(open(os.environ["REPO"] + "/examples/apexcharts-price-chart.yaml"))
dashboard = {"title": "Grid Price", "views": [{"title": "Prices", "cards": [card]}]}
yaml.safe_dump(dashboard, open(os.environ["DEMO"] + "/config/ui-lovelace.yaml", "w"), sort_keys=False)
EOF
restart_hass
python scripts/demo-drive onboard
```

Expected: `onboarded`. The card file is loaded as a dashboard resource from
`config/www/` instead of HACS, and the dashboard contains the **example file's
card verbatim**, exactly what an operator pastes from the README. Home
Assistant logs a warning that Grid Price is a custom integration; that is
normal.

Log in to `http://localhost:8123` with user `demo`, password `demo`
and open the **Prices** dashboard at `http://localhost:8123/lovelace/0`.

## Step 1 - Live data (US-01, US-03)

```bash
python scripts/demo-drive setup
sleep 8
python scripts/demo-drive states
```

Expected: `type=create_entry`, then every Grid Price entity, including
`sensor.grid_price_price_horizon` whose state is an ISO timestamp. Before about
13:00 Berlin time tomorrow is not published, so the horizon is the end of
today's delivery day (Berlin midnight, in UTC) and
`binary_sensor.grid_price_tomorrow_data_available` is `off`; after publication
the horizon is the end of tomorrow. Reload the dashboard.

Checkpoint: the card header shows the current price in ct/kWh (for example `14.89`), the axis is in ct/kWh, "Now" marks
the present, and columns cover today (and tomorrow once published). Columns end
at the horizon.

The columns before the browser's local midnight are cut off when the browser is
not in Berlin's time zone: the chart's days follow the browser (documented in
the README).

## Step 2 - Offline data: negative prices (US-01, US-03)

```bash
restart_hass negative
python scripts/demo-drive states
```

`demo-seed-cache` writes synthetic prices (not market data) into the entry's
cache and `$DEMO/offline` blocks HTTPS, so the entities run from the cache.
Expected states: `sensor.grid_price_refresh_status` `error` with
`communication` (the simulated outage), tomorrow's binary sensor `on`, the
daily minimum `-0.07`, the maximum `0.17`, and a price horizon at the end of
tomorrow. Reload the dashboard.

Checkpoint: columns below zero are red, others blue, for both days; the header
shows the current price.

## Step 3 - Offline data: a gap (US-01, US-03)

```bash
restart_hass gap
python scripts/demo-drive states | grep -E 'price_horizon|current_price'
```

Expected: the price horizon is the start of the gap (07:00 UTC in winter, the
gap being 08:00-11:00 Berlin time), although prices exist after it. Reload the
dashboard.

Checkpoint: a gap of missing columns where the prices are missing, no zero
columns, and the rest of both days drawn.

## Step 4 - Empty `prices` attribute (US-03 only)

The integration only produces an empty list when nothing is cached for either
day, which cannot be set up offline. To see how the card reacts, overwrite the
attribute through the REST API (this is the card check only; the sensor itself
is covered by `tests/test_sensor.py`):

```bash
python - <<'EOF'
import json, os, urllib.request
token = json.load(open(os.environ["DEMO"] + "/auth.json"))["token"]
headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
url = "http://localhost:8123/api/states/sensor.grid_price_price_horizon"
current = json.load(urllib.request.urlopen(urllib.request.Request(url, headers=headers)))
body = {"state": "unknown", "attributes": {**current["attributes"], "prices": []}}
request = urllib.request.Request(url, json.dumps(body).encode(), headers, method="POST")
print(urllib.request.urlopen(request).status)
EOF
```

Expected: `200`. Reload the dashboard.

Checkpoint: no error; the card shows apexcharts-card's "Loading..." in the
chart area, the "Now" marker and the header price. The next restart or update of
the sensor restores the real attribute.

## Step 5 - Long-term statistics and the unrecorded attribute (US-01, US-02)

```bash
python - <<'EOF'
import asyncio, json, os, aiohttp
token = json.load(open(os.environ["DEMO"] + "/auth.json"))["token"]
async def main():
    async with aiohttp.ClientSession() as s, s.ws_connect("http://localhost:8123/api/websocket") as ws:
        await ws.receive_json()
        await ws.send_json({"type": "auth", "access_token": token})
        await ws.receive_json()
        await ws.send_json({"id": 1, "type": "recorder/list_statistic_ids"})
        for item in (await ws.receive_json())["result"]:
            if "grid_price" in item["statistic_id"]:
                print(item["statistic_id"], item["has_mean"], item["statistics_unit_of_measurement"])
asyncio.run(main())
EOF
python - <<'EOF'
import os, sqlite3
db = sqlite3.connect(f"file:{os.environ['DEMO']}/config/home-assistant_v2.db?mode=ro", uri=True)
rows = db.execute(
    "select count(*), sum(a.shared_attrs like '%\"prices\"%') from states s "
    "join states_meta m on m.metadata_id = s.metadata_id "
    "join state_attributes a on a.attributes_id = s.attributes_id "
    "where m.entity_id = 'sensor.grid_price_price_horizon'"
).fetchone()
print("recorded horizon states, of which with prices:", rows)
EOF
```

Expected: exactly one line, `sensor.grid_price_current_price True EUR/kWh`
(no other price sensor has statistics). The recorded horizon states contain
the `prices` attribute only if you ran Step 4, because states written through
the REST API bypass the sensor's unrecorded-attributes list. Without Step 4 the
second number is `0` or `None`.

## Step 6 - Failure and recovery

| Situation | What you see | Recovery |
| --- | --- | --- |
| apexcharts-card is not installed or the resource URL is wrong | The card shows "Custom element doesn't exist: apexcharts-card" | Install apexcharts-card v2.x through HACS, then hard-reload the browser |
| Entity IDs differ from the defaults | The card shows an error or an empty chart | Replace the two entity IDs in the YAML (README) |
| The price horizon is unknown | Header still shows the price if known; the chart shows the cached columns, even past the gap | Nothing; check `sensor.grid_price_refresh_status` |
| Browser outside Berlin's time zone | Day boundaries differ from delivery days | None; documented |

## Step 7 - Cleanup (repeatability)

```bash
kill "$(cat "$DEMO/hass.pid")"   # numeric PID if substitution is forbidden
sleep 8
rm -rf "$DEMO"
```

Expected: the instance stops and no state remains, including the card file,
the seeded caches and the dashboard. The demo can be repeated from Step 0.

## UI equivalents and operator verification

- Adding the card by hand (dashboard > Edit > Add card > Manual) and pasting
  the README's YAML was not executed; the demo loads the same text through a
  YAML dashboard. Awaiting operator verification.
- Installing apexcharts-card through **HACS** requires a public repository and
  is not exercised while the repository is private. Awaiting operator
  verification.
- The **statistics-graph card** and the Energy dashboard's current-price option
  are documented only; the demo verifies that Home Assistant lists the current
  price for long-term statistics, not the hourly compilation itself.

## Recorded run

- **Date:** 2026-12-13, about 00:15-00:30 UTC (01:15-01:30 Berlin), Home
  Assistant 2026.10.4, devcontainer, live ENTSO-E access with the operator's
  token (never printed or recorded). Code revision tested: `17a573a`, plus the
  uncommitted README sentence about the empty chart and this demo's scripts.
- **Change after the run:** the example card was switched to ct/kWh and the
  live and negative-price checkpoints were repeated with the new card (header
  `14.89 ct/kWh` live, negative columns red below `0.0` on a `-10`..`20` axis).
- **Deviations:** `kill` was run with the numeric PID because the agent shell
  forbids command substitution in `kill`. The browser session was authorized by
  writing the demo user's tokens into the browser's local storage through the
  automation tool instead of typing the password.
- **A defect found:** the first live setup failed with "unknown": ENTSO-E's
  unpublished-day answer now reads `No matching data found for Data item ...`
  and the client only accepted the bare phrase. Fixed in `17a573a` (client test
  added) and re-run.
- Prices are not recorded in this repository.

| Step | Result |
| --- | --- |
| 0 Instance and card | Passed: `onboarded`; the dashboard loads the card resource. |
| 1 Live data | Passed: entry created; price horizon `2026-12-13T23:00:00+00:00` (tomorrow unpublished, tomorrow sensor `off`, refresh `ok`); card shows header price, "Now" marker and 96 columns for the Berlin day. |
| 2 Negative prices | Passed: refresh `error`/`communication`, minimum `-0.07`, maximum `0.17`, horizon `2026-12-14T23:00:00+00:00`; negative columns red, others blue over both days. |
| 3 Gap | Passed: horizon `2026-12-13T07:00:00+00:00`; a gap of missing columns, nothing drawn as zero. |
| 4 Empty attribute | Passed: card shows "Loading..." with the header price, no error. |
| 5 Statistics | Passed: only `sensor.grid_price_current_price` listed (mean, EUR/kWh, the sensor's own unit). Every state the integration wrote had no `prices` attribute (97 bytes); the only row with `prices` was Step 4's REST write. |
| Live token / HACS / manual paste | See "UI equivalents": awaiting operator verification. |
