# European Electricity Prices rename demo

Repeatable operator demonstration of US-01 to US-04 against a **disposable**
Home Assistant instance. Nothing here touches your development `config/`. The
recorded run is at the end.

## Prerequisites

- A checkout at the revision to test (`git rev-parse HEAD`).
- The devcontainer (Home Assistant **2026.10.4**), `curl`, `gh` signed in, and a
  free port 8123.
- Outbound HTTPS to `web-api.tp.entsoe.eu`. ENTSO-E often needs 15 to 30 seconds
  to answer, so allow long timeouts.
- `ENTSOE_SECURITY_TOKEN` (see the [README](../../README.md#get-an-entso-e-token)).
  Never print or paste it.
- A browser that reaches `http://localhost:8123` for Steps 5 and 6.

## Values defined once

```bash
export REPO=/workspaces/ha-grid-price
export DEMO=/tmp/european-electricity-prices-demo
export EEP_DEMO_DIR="$DEMO"
cd "$REPO"
test -n "$ENTSOE_SECURITY_TOKEN" && echo "token present"
```

## Step 1 - Start a clean instance (US-04)

```bash
rm -rf "$DEMO" && mkdir -p "$DEMO/config"
ln -s "$REPO/custom_components" "$DEMO/config/custom_components"
printf 'logger:\n  default: info\n  logs:\n    custom_components.european_electricity_prices: debug\nrecorder:\nhistory:\nlogbook:\n' > "$DEMO/config/configuration.yaml"
hass --config "$DEMO/config" > "$DEMO/hass.log" 2>&1 &
echo $! > "$DEMO/hass.pid"
until [ "$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8123/api/)" = 401 ]; do sleep 2; done; sleep 12
python scripts/demo-drive onboard
```

Expected: `onboarded`. `$DEMO/hass.log` loads `european_electricity_prices` (the
usual "not tested by Home Assistant" warning) and contains no `grid_price`.

## Step 2 - Add the integration under the new name (US-01)

```bash
python scripts/demo-drive setup
```

Expected, after about 15 seconds: `type=create_entry errors=None
title=European Electricity Prices`. In the UI (Step 5) the device is also named
**European Electricity Prices**.

## Step 3 - New entity IDs (US-01)

```bash
python scripts/demo-drive states
```

Expected: nine entities, all with the prefix `european_electricity_prices_`:
`sensor.…_current_price` (a number, `auction` attribute `sdac`), `…_next_price`,
`…_minimum_price_today`, `…_maximum_price_today`, `…_average_price_today`,
`…_price_horizon` (a timestamp at the end of known prices),
`binary_sensor.…_tomorrow_data_available`, `…_refresh_status` = `ok` and
`…_last_successful_refresh`. The cache file is
`$DEMO/config/.storage/european_electricity_prices.<entry id>`.

## Step 4 - The action (US-01)

```bash
python scripts/demo-drive prices today
python scripts/demo-drive prices tomorrow
```

Expected: `status=complete`, `zone=DE_LU`, `unit=EUR/kWh`, `intervals=96` for
both days (tomorrow is published after about 13:00 Berlin time; earlier it
reports `no_data`). The call is `european_electricity_prices.get_prices`.

## Step 5 - Icon and example card (US-02, US-03) - browser

1. Open **Settings > Devices & services**: the integration shows the new icon
   (clock with a lightning bolt and euro sign on blue) at small and large sizes.
2. Paste the ApexCharts card from the README (or
   [examples/apexcharts-price-chart.yaml](../../examples/apexcharts-price-chart.yaml))
   into a dashboard with apexcharts-card installed: it is titled **European
   Electricity Prices** and draws today's and tomorrow's columns.
3. Automated part, no browser needed:

```bash
python -m pytest -q tests/test_example_card.py
python - <<'EOF'
from PIL import Image
for f in ("icon.png", "icon@2x.png"):
    i = Image.open("custom_components/european_electricity_prices/brand/" + f)
    print(f, i.size, i.mode, "corner alpha", i.getpixel((0, 0))[3])
EOF
```

Expected: 2 passed; `icon.png (256, 256) RGBA`, `icon@2x.png (512, 512) RGBA`,
corner alpha 0.

## Step 6 - Repository (US-03)

```bash
gh repo view --json name,visibility -q '.name + " " + .visibility'
git remote get-url origin
git fetch && echo fetch ok
```

Expected: `ha-european-electricity-prices PRIVATE`, the remote URL
`https://github.com/ThomasPiskol/ha-european-electricity-prices.git`, `fetch ok`.

## Step 7 - Final checks

```bash
python -m ruff check . && python -m ruff format . --check && python -m pytest -q
git grep -nIE 'grid_price|grid-price|Grid Price|GridPrice|GP_DEMO' -- . \
  ':!docs/2026-12-06-*' ':!docs/2026-12-12-*' \
  ':!docs/2026-12-13-rename-european-electricity-prices/*' ':!docs/adr/0005-*'
```

Expected: both linters clean, all tests pass, and the leftover-name check prints
nothing.

## Cleanup

```bash
kill "$(cat "$DEMO/hass.pid")"; sleep 10   # use the numeric PID if substitution is forbidden
rm -rf "$DEMO"
```

## Recorded run

Tested revision `9e9c565` (code and tests; later commits only change documents),
2026-12-13, by the main agent in the devcontainer with the real token (never
printed).

| Step | Result |
| --- | --- |
| 1 | Clean instance started; `onboarded`; log has no `grid_price` match. |
| 2 | `type=create_entry errors=None title=European Electricity Prices`; the device name read through a template is `European Electricity Prices`. |
| 3 | Nine `european_electricity_prices_*` entities; current price 0.17923 EUR/kWh (`sdac`), `refresh_status` `ok`, price horizon `2026-12-14T23:00:00+00:00`, tomorrow-data sensor `on`; `price_horizon` `prices` has 192 entries (`start`, `end`, `price`); storage file `european_electricity_prices.<entry id>`. |
| 4 | Today and tomorrow: `status=complete`, `zone=DE_LU`, `unit=EUR/kWh`, 96 intervals each. |
| 5 | Automated part passed: 2 tests; icons 256×256 and 512×512 RGBA with corner alpha 0. The maintainer's screenshots confirm the card: title **European Electricity Prices**, header `19,11 ct/kWh`, "Now" marker, 48 hours of columns; the entity dialog shows `0,19112 EUR/kWh` as intended. **Awaiting operator verification:** none left. The maintainer's screenshot of Settings > Devices & services shows the new icon on the integration card. |
| 6 | `ha-european-electricity-prices PRIVATE`; `origin` is the new URL; `git fetch` succeeds. |
| 7 | `ruff check` and `ruff format --check` clean; 157 tests passed; leftover-name check prints nothing. |

The only log warning from the integration was the standard custom-integration
notice. The demo instance was stopped and `/tmp/european-electricity-prices-demo`
removed; a leftover `/tmp/grid-price-demo` from the earlier epic was removed too.
