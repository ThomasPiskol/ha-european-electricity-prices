# Grid Price epic demo

Repeatable operator demonstration of every operator-visible story (US-01 to
US-07) against a **disposable** Home Assistant instance. Nothing here touches
an existing installation. The recorded run and its results are at the end.

## Prerequisites

- A checkout of this repository at the revision to test (`git rev-parse HEAD`).
- The devcontainer environment (Home Assistant **2026.6.4**, `hass --version`)
  or an equivalent Python environment, with `curl`.
- Outbound HTTPS access to `web-api.tp.entsoe.eu` and a free port 8123.
- A real ENTSO-E security token in `ENTSOE_SECURITY_TOKEN` (see
  [README](../../README.md#get-an-entso-e-token)). Never print or paste it; the
  helper script reads it from the environment and does not echo it. Do not
  commit captured prices.
- No other Home Assistant must be using port 8123.

## Values defined once

```bash
export REPO=/workspaces/ha-grid-price     # your checkout
export DEMO=/tmp/grid-price-demo          # disposable state, deleted in cleanup
export GP_DEMO_DIR="$DEMO"                # helper script state (HA access token)
export GP_DEMO_OFFLINE_FLAG="$DEMO/offline"   # while this file exists, HTTPS fails
cd "$REPO"
test -n "$ENTSOE_SECURITY_TOKEN" && echo "token present"
```

Every later step assumes these variables and that you are in `$REPO`.
`scripts/demo-drive` talks to Home Assistant's REST API; `scripts/demo-offline`
is a `PYTHONPATH` hook that makes outbound HTTPS fail while the flag file
exists, so an upstream outage can be simulated without root.

## Step 0 - Create and start the instance (US-06 manual installation)

```bash
rm -rf "$DEMO" && mkdir -p "$DEMO/config"
ln -s "$REPO/custom_components" "$DEMO/config/custom_components"
printf 'default_config:\nlogger:\n  default: info\n  logs:\n    custom_components.grid_price: debug\n' > "$DEMO/config/configuration.yaml"

PYTHONPATH="$REPO/scripts/demo-offline" hass --config "$DEMO/config" > "$DEMO/hass.log" 2>&1 &
echo $! > "$DEMO/hass.pid"
until [ "$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8123/api/)" = 401 ]; do sleep 2; done
python scripts/demo-drive onboard
```

Expected: `onboarded`. The symlink is the "copy the folder into
`custom_components`" step of the README without copying files.
Home Assistant logs a warning that Grid Price is a custom integration; that is
normal. Unrelated errors about missing optional packages for unrelated
default integrations (for example `turbojpeg`) can be ignored.

## Step 1 - Rejected token (US-01)

```bash
python scripts/demo-drive bad-token
```

Expected: `type=form errors={'base': 'auth'}`. No entry is created and the
fake token is never sent anywhere except to ENTSO-E, which rejects it.

## Step 2 - Setup with the real token (US-01)

```bash
python scripts/demo-drive setup
sleep 15
python scripts/demo-drive states
```

Expected: `type=create_entry ... title=DE-LU day-ahead prices`, then eight
entities (the script lists them with `integration_entities`):

- `sensor.grid_price_current_price` carries the `auction` attribute `sdac`;
- `sensor.grid_price_next_price`, `sensor.grid_price_minimum_price_today`,
  `sensor.grid_price_maximum_price_today`, `sensor.grid_price_average_price_today` have numeric states
  (EUR/kWh);
- `binary_sensor.grid_price_tomorrow_data_available` is `on` when tomorrow's prices are
  published (after about 13:00 Berlin, see Step 6);
- `sensor.grid_price_refresh_status` is `ok` and `sensor.grid_price_last_successful_refresh` is a
  timestamp.

To select the EXAA auction instead, run `python scripts/demo-drive remove`
and then `python scripts/demo-drive setup exaa`; `sensor.grid_price_current_price` then
reports `auction` `exaa`.

## Step 3 - Schedules for automations (US-02, US-04)

```bash
python scripts/demo-drive prices today
python scripts/demo-drive prices tomorrow
```

Expected for each: `status=complete refresh_status=ok error_category=None
zone=DE_LU unit=EUR/kWh intervals=96` (96 fifteen-minute intervals on a normal
day; 92 or 100 on daylight-saving days, never forced to 24 or 96), and a
`first=` start that is Berlin midnight in UTC (`T23:00:00+00:00` in winter,
`T22:00:00+00:00` in summer). The `tomorrow` call fails with an HTTP error
instead of an empty success if tomorrow was never fetched (Step 6).

## Step 4 - Failure while valid prices are cached (US-05, US-07)

Simulate an unreachable upstream, restart Home Assistant and observe that
cached prices keep working while the failure is visible:

```bash
touch "$GP_DEMO_OFFLINE_FLAG"
kill "$(cat "$DEMO/hass.pid")"
sleep 10
PYTHONPATH="$REPO/scripts/demo-offline" hass --config "$DEMO/config" > "$DEMO/hass.log" 2>&1 &
echo $! > "$DEMO/hass.pid"
until [ "$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8123/api/)" = 401 ]; do sleep 2; done
sleep 30
python scripts/demo-drive states
python scripts/demo-drive prices tomorrow
```

Expected: price sensors and `binary_sensor.grid_price_tomorrow_data_available` keep their
values; `sensor.grid_price_refresh_status` is `error`, its `error_category` is
`communication`, and `sensor.grid_price_last_successful_refresh` is the **restored** time
from before the restart (not the restart time). The action returns the cached
`status=complete` schedule with `refresh_status=error
error_category=communication` and the same old `last_successful_refresh`.

## Step 5 - Recovery (US-05)

```bash
rm "$GP_DEMO_OFFLINE_FLAG"
sleep 100
python scripts/demo-drive states | grep refresh
python scripts/demo-drive prices tomorrow
```

Expected: after the next retry (backoff starts at one minute),
`sensor.grid_price_refresh_status` is `ok`, `error_category` empty and
`sensor.grid_price_last_successful_refresh` is newer than in Step 4. To retry at once
instead of waiting, run `python scripts/demo-drive reload`.

## Step 6 - Tomorrow's prices not yet published (US-04, US-05)

Time-window dependent: only observable on a Berlin morning, before SDAC prices
are normally published (about 13:00 Berlin; 11:15 for EXAA). On a fresh
instance (repeat Steps 0 and 2 then) the expected result is:
`binary_sensor.grid_price_tomorrow_data_available` `off`, `sensor.grid_price_refresh_status` `ok`
(not an error), and `python scripts/demo-drive prices tomorrow` reporting an
HTTP error because nothing is cached for tomorrow. Grid Price does not request
tomorrow before the expected publication time and keeps polling every 15
minutes afterwards. Behavior at and after the publication time, including a
valid no-data response, is covered by `tests/test_refresh.py` and
`tests/test_services.py`.

## Step 7 - Cleanup (US-07 entry removal, US-06 repeatability)

```bash
python scripts/demo-drive remove
ls "$DEMO/config/.storage" | grep grid_price || echo "cache removed with the entry"
kill "$(cat "$DEMO/hass.pid")"
sleep 8
rm -rf "$DEMO"
```

Expected: `removed`, then the storage file `grid_price.<entry id>` is gone, the
instance stops and no state remains. The demo can be repeated from Step 0.

## UI equivalents (operator verification)

The helper script performs the same operations through the REST API. The UI
equivalents below follow the [README](../../README.md); they were **not**
executed in the recorded run because the demo environment has no Home Assistant
frontend package. Awaiting operator verification:

1. **Settings > Devices & services > Add integration > Grid Price**: the form
   shows the token field (masked), the auction selector and the text on how to
   obtain ENTSO-E API access.
2. After setup open the **Grid Price** device and check the entities of Step 2.
3. **Developer tools > Actions**: run `grid_price.get_prices` with the entry and
   `day` `tomorrow` and compare it with Step 3.
4. **Configure** on the entry switches the auction; the entry reloads.
5. **Reauthentication** (token revoked at ENTSO-E) and rate limiting could not
   be provoked without altering the operator's ENTSO-E account; they remain
   verified only by the automated tests.
6. **HACS** installation requires an owner-controlled public repository and is
   not exercised while the repository is private.

## Recorded run

- **Date:** 2026-12-12, about 18:25-18:33 UTC (19:25 Berlin), Home Assistant
  2026.6.4, devcontainer, live ENTSO-E access with the operator's token (never
  printed or recorded). Revision tested: `1707a7b`. The later commit `a0bb22f`
only moves the config-flow access link into a description placeholder (no
effect on the steps below) and the remaining commits are documentation.
- **Method:** the commands above were run from a clean `$DEMO`. One deviation:
  `kill "$(cat ...)"` was run with the numeric PID because the agent shell does
  not allow command substitution in `kill`.
- **Prices are not recorded** in this repository.

| Step | Result |
| --- | --- |
| 0 Instance and onboarding | Passed: `onboarded`. |
| 1 Rejected token | Passed: `type=form errors={'base': 'auth'}`; no entry created. |
| 2 Setup (SDAC) | Passed: `create_entry`; all eight entities existed; `current_price.auction` `sdac`; `refresh_status` `ok`; `tomorrow_data_available` `on`. |
| 2 Setup (EXAA) | Passed: `current_price.auction` `exaa`, `refresh_status` `ok`, `get_prices today` `complete` with 96 intervals. |
| 3 Schedules | Passed: today and tomorrow `status=complete refresh_status=ok error_category=None zone=DE_LU unit=EUR/kWh intervals=96`; first interval at `23:00:00+00:00` (Berlin winter midnight). |
| 4 Offline restart | Passed: prices and `tomorrow_data_available` unchanged; `refresh_status` `error`, `error_category` `communication`; `last_successful_refresh` kept the pre-restart value (18:28:42). The action returned the cached `complete` schedule with the same failure fields. |
| 5 Recovery | Passed: with the outage lifted, `refresh_status` returned to `ok` without intervention and `last_successful_refresh` advanced (18:31:05). |
| 6 Tomorrow not yet published | **Not executed**: only observable on a Berlin morning before publication. Covered by `tests/test_refresh.py` and `tests/test_services.py`. Awaiting operator verification before about 13:00 Berlin. |
| 7 Cleanup | Passed: `removed`; `.storage/grid_price.<entry id>` deleted with the entry; instance stopped; `$DEMO` removed. |

Observation: ENTSO-E answered slowly during the run (one fetch took about 30
s, another about 80 s). One setup attempt immediately after switching auctions
timed out and the flow reported the documented `connection` error; a retry
succeeded. This is upstream latency, not a Grid Price failure.

Not exercised and awaiting operator verification: the UI steps above, the
re-authentication flow, rate limiting, the other failure categories, and HACS
installation (private repository).
