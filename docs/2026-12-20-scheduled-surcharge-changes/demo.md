# Scheduled surcharge changes demo

Repeatable operator demonstration of the `scheduled-surcharge-changes` epic
(US-01 to US-05) against a **disposable** Home Assistant instance with
synthetic prices. Nothing here touches your development `config/` or an existing
installation, and no data source or token is needed. The recorded run is at the
end.

- **Starting revision of the epic:** `fb05907e29bcab312af77ed5b2f0b150453ec0ba`.
- **Revision demonstrated:** `d65d52c`, the epic code after the final review,
  plus the demo helper commands in `scripts/demo-drive` committed with this
  guide.
- Evidence per task is in [reports/](reports/); the final review is
  [code-review.md](code-review.md); the stories are in
  [user-stories.md](user-stories.md).

## Prerequisites

- A checkout at the revision to test and the devcontainer environment (Home
  Assistant **2026.10.4**), with `curl`. The first start of a fresh Home
  Assistant may install core requirements; if a start hangs, stop it and start
  it once more.
- The module URL carries a version (`?v=3.2.0`, the version `scripts/setup`
  pins). Home Assistant lets browsers cache `/local/` files for 31 days, so a
  browser that once loaded another apexcharts-card from `localhost:8123` would
  keep it and fail with "Bad yaxis min/max format".
- The chart card of Step 3a needs the apexcharts-card module, which the
  devcontainer keeps in `config/www/` (installed by `scripts/setup`), and a
  browser.
- For the screenshots only, a browser and the capture method in
  [docs/agents/demo-screenshots.md](../agents/demo-screenshots.md). The steps
  themselves run without a browser: `scripts/demo-drive` makes the calls the
  dialogs make.
- The prices are synthetic and the outage flag blocks outbound HTTPS, so the
  SMARD data source is never contacted and its cache is seeded.

## Values defined once

```bash
export REPO=/workspaces/ha-grid-price             # your checkout at the revision to test
export DEMO=/tmp/gep-demo
export GEP_DEMO_DIR="$DEMO"                       # state of scripts/demo-drive
export GEP_DEMO_OFFLINE_FLAG="$DEMO/offline"      # blocks outbound HTTPS while the file exists
cd "$REPO"
start_hass() {   # argument: the port Home Assistant answers on
  (cd "$DEMO" && PYTHONPATH="$REPO/scripts/demo-offline" setsid hass --config "$DEMO/config" \
     >> "$DEMO/hass.log" 2>&1 < /dev/null &)
  until [ "$(curl -s -o /dev/null -w '%{http_code}' http://localhost:$1/api/)" = 401 ]; do sleep 2; done
  sleep 25
}
d() { python scripts/demo-drive "$@"; }
```

`stop_hass` is `kill <pid>` with the PID from
`ps -eo pid,args | grep "[b]in/hass --config /tmp/gep-demo"`, followed by a
`sleep 12`. `d` is `scripts/demo-drive`; its commands used here are `onboard`,
`setup`, `options-menu`, `add-surcharge <kind> <name> <ct-or-%>`,
`schedule-surcharge <name> <date> <value>`, `surcharges-json [rows]` (submits the
Surcharges form with a JSON list of rows, or unchanged without an argument),
`breakdown <today|tomorrow>`, `chart-dashboard`, `states` and `files`. Every `add-surcharge` and
`schedule-surcharge` reloads the entry, so wait about ten seconds after each.

Dates below are those of the recorded run (today **2026-12-20**, tomorrow
**2026-12-21**). Use your own tomorrow in the `schedule-surcharge` commands that
name it.

## Step 0 - Start a clean instance

```bash
rm -rf "$DEMO" && mkdir -p "$DEMO/config"
ln -s "$REPO/custom_components" "$DEMO/config/custom_components"
printf 'logger:\n  default: info\n  logs:\n    custom_components.german_electricity_prices: debug\nrecorder:\nhistory:\nlogbook:\nfrontend:\n  extra_module_url:\n    - /local/apexcharts-card.js?v=3.2.0\n' > "$DEMO/config/configuration.yaml"
mkdir -p "$DEMO/config/www" && cp config/www/apexcharts-card.js "$DEMO/config/www/"
touch "$DEMO/offline"
start_hass 8123
d onboard
```

Expected: `onboarded`. For screenshots, Home Assistant must sit behind the
capture proxy (see the screenshot document): stop it, set `"server_port": 8125`
in `$DEMO/config/.storage/http`, run `start_hass 8125`, and later start
`scripts/demo-screenshot-proxy` on port 8123. Do that before Step 1 and keep
using port 8123 for `d`.

## Step 1 - An entry without surcharges, and the new menu (US-02 AC1)

```bash
d setup smard
sleep 8
# stop Home Assistant, then seed prices and start it again
python scripts/demo-seed-cache distinct
start_hass 8125   # or 8123 without the proxy
d states | sed -n 2,6p
d options-menu
```

Expected: `setup` prints `type=create_entry`. After seeding, the current price
equals the day-ahead price (about `0.18`), because there are no surcharges.
`options-menu` prints `menu=['data_sources', 'surcharges']`: one **Surcharges**
entry, and none of *Add*, *Edit*, *Remove* or *Reorder surcharge*. Screenshot
[01](screenshots/01-options-menu.png).

## Step 2 - Build the list (US-02, US-04)

```bash
d add-surcharge fixed "Supplier markup" 1.5;  sleep 10
d add-surcharge fixed "Network charges" 9.85; sleep 10
d add-surcharge fixed "Electricity tax" 2.05; sleep 10
d add-surcharge fixed "Levies" 2.73;          sleep 10
d add-surcharge percent_of_subtotal "VAT" 19; sleep 10
d breakdown today
```

Expected: every command prints `type=create_entry`. The breakdown lists the
five surcharges in this order with the amounts `0.015`, `0.0985`, `0.0205`,
`0.0273` and VAT of the subtotal, for the day-ahead price shown (in the recorded
run `0.21932`: subtotal `0.38062`, VAT `0.072318`, price `0.452938`). The
stored options keep each base `value` as a decimal string in EUR/kWh or as a
fraction, as before.

## Step 3 - Schedule values (US-01, US-03)

Schedule a value that takes effect tomorrow, one that abolishes a charge
tomorrow with 0, and two later ones:

```bash
d schedule-surcharge "Levies" 2026-12-21 2.51;          sleep 10
d schedule-surcharge "Electricity tax" 2026-12-21 0;    sleep 10
d schedule-surcharge "Network charges" 2027-01-01 9.12; sleep 10
d schedule-surcharge "Network charges" 2027-07-01 9.4;  sleep 10
d breakdown today
d breakdown tomorrow
```

Expected:

- today's breakdown is unchanged from Step 2: the intervals of today use the
  base values;
- tomorrow's first interval (`start` 23:00 UTC today, which is 00:00 Berlin
  time) uses the scheduled values: `Electricity tax=0.0`, `Levies=0.0251`
  and, for the same day-ahead price, VAT `0.068005` and price `0.425925`
  (`(0.21932 + 0.015 + 0.0985 + 0 + 0.0251) * 1.19`). The scheduled values for
  2027 change nothing yet, and the value 0 removes the charge from the
  breakdown (US-01 AC4).

The entities follow the current interval, which is still today's: `d states`
shows the current price from the base values. In the browser, **Configure >
Surcharges** shows the description with each timeline, for example
`2. Network charges, fixed amount: 9.85 ct/kWh → from 2027-01-01: 9.12 → from
2027-07-01: 9.4` and `3. Electricity tax, fixed amount: 2.05 ct/kWh → from
2026-12-21: 0`, the rows with their names only, and the preview's current
price under the list. Screenshot [02](screenshots/02-surcharge-list.png).

## Step 3a - The chart card (US-01 AC5)

```bash
d chart-card
d chart-dashboard
```

Expected: `chart-card` prints a `custom:apexcharts-card` with the current price, the
day-ahead price, one series per surcharge in list order, and the dynamic tariff.
`chart-dashboard` puts that card, generated once, on a dashboard **Price chart**
(`saved=True`). Open it in the browser at `/price-chart/price-chart`: the areas
step at **midnight between today and tomorrow** where the scheduled values take
effect. The *Electricity tax* area disappears (its value is 0 from tomorrow), the
*Levies* area gets thinner, and the dynamic tariff line steps down, without the
card being regenerated. The *Network charges* area stays the same, as its
scheduled values start in 2027. Screenshot [07](screenshots/07-chart-card.png).

## Step 4 - The row dialogs (US-02 AC2, US-03 AC1)

In the browser, in **Configure > Surcharges**:

1. Press the pencil of **Network charges**: the dialog has the name, the kind
   as a dropdown, the value (unit-less, labelled with both units), the
   *absolute* switch, and **Scheduled values** with the two stored values in
   date order. Screenshot [03](screenshots/03-surcharge-dialog.png).
2. Press the pencil of a scheduled value: a date picker and the value.
   Screenshot [04](screenshots/04-scheduled-value-dialog.png). **Cancel** both
   dialogs.
3. Press **Add** and open the **Kind** dropdown: the three kinds are listed
   with their units. Screenshot [05](screenshots/05-add-surcharge.png).
   **Cancel**.

Nothing is stored by any of these steps. Closing the whole form without
**Submit**, even after deleting a row, changes nothing.

## Step 5 - Rejected lists (US-02 AC5, US-03 AC2 and AC3)

```bash
d surcharges-json '[{"name":"Network charges","kind":"fixed","value":9.85},{"name":"network CHARGES","kind":"fixed","value":1}]'
d surcharges-json '[{"name":"Network charges","kind":"percent_of_subtotal","value":9.85,"schedule":[{"effective_date":"2027-01-01","value":9.12}]}]'
```

Expected, each with `type=form` and nothing saved:

1. `errors={'surcharges': 'duplicate_name'}` and
   `placeholders={'name': 'network CHARGES', 'position': '2'}`;
2. `errors={'surcharges': 'kind_changed_with_schedule'}` and
   `placeholders={'name': 'Network charges', 'position': '1'}`: the kind
   cannot change while the surcharge has scheduled values.

In the browser, change the kind of **Network charges** to a percentage, press
**Save** and **Submit**: the message above the list reads *Network charges: the
kind cannot change while it has scheduled values. Remove them first.* and the
list keeps your change. (The preview above it says the list is not valid yet;
the preview cannot name the surcharge.) Screenshot
[06](screenshots/06-list-error.png). Close the form without **Submit**.

Other rejections (more than 10 scheduled values, a duplicate effective date,
percentages out of range, an empty name, more than 20 surcharges) are covered by
`python -m pytest -q tests/test_config_flow.py -k "scheduled or error"`, with
each message read in full.

## Step 6 - Submitting unchanged keeps the options (US-04 AC2)

```bash
dump() { python -c "
import json
for e in json.load(open('$DEMO/config/.storage/core.config_entries'))['data']['entries']:
    if e['domain'] == 'german_electricity_prices': print(json.dumps(e['options'], sort_keys=True))"; }
dump > /tmp/gep-before.json
d surcharges-json
sleep 8
dump > /tmp/gep-after.json
cmp /tmp/gep-before.json /tmp/gep-after.json && echo "options unchanged"
```

Expected: `type=create_entry` and `options unchanged`. Options stored before this
epic, with no `schedule`, load and price exactly as before (US-04 AC1 and AC3);
that is covered by the tests that set up entries with the earlier format:
`python -m pytest -q tests/test_tariff.py tests/test_config_flow.py -k "unchanged or round_trip or stored"`.

## Step 7 - Remove all surcharges (US-02 AC8)

```bash
d surcharges-json '[]'
sleep 10
d states | sed -n 2,3p
d breakdown tomorrow | head -3
d files
```

Expected: `type=create_entry` with no confirmation step; the current price equals
the day-ahead price again, tomorrow's breakdown has no surcharges, and `files`
shows `options_keys=['surcharges']` (an empty list).

## Step 8 - The tests

```bash
scripts/lint
python -m pytest -q
```

Expected: no changes from lint, and all tests pass, among them the tests that
fix a clock across an effective date, including the spring daylight-saving day
(`tests/test_sensor.py`, `tests/test_services.py`, `tests/test_tariff.py`).

## Cleanup

```bash
kill <pid of Home Assistant>; kill <pid of scripts/demo-screenshot-proxy>
rm -rf "$DEMO" /tmp/gep-shots /tmp/gep-before.json /tmp/gep-after.json
```

## Findings

- The preview error is general. Home Assistant fills an error with the
  placeholders of the form's last description, so the preview cannot name the
  surcharge; the message after **Submit** does.
- The preview shows its general error next to the message of the last
  **Submit** until the list is valid again.
- The Kind dropdown, and the labels inside the dialogs, show the English texts
  because the system language of the run was English; with German they are
  German, and with another language English.

## Recorded run

Run on 2026-12-20 at revision `d65d52c` with the helper commands of this
commit, on Home Assistant 2026.10.4, from the clean start of Step 0, behind the
screenshot proxy. All expected results were met:

| Step | Result |
|---|---|
| 1 | `menu=['data_sources', 'surcharges']`; current price `0.18413` = day-ahead price. |
| 2 | Five `create_entry`; breakdown for day-ahead `0.21932`: `0.015`, `0.0985`, `0.0205`, `0.0273`, VAT `0.072318`, price `0.452938`. |
| 3 | Today unchanged (`0.452938`). Tomorrow: `Electricity tax=0.0`, `Levies=0.0251`, VAT `0.068005`, price `0.425925`, which matches the hand calculation. |
| 3a | The chart steps at the midnight of 2026-12-21 as described: Electricity tax gone, Levies thinner, tariff line lower. |
| 4 | Dialogs as in the screenshots; nothing stored. |
| 5 | `duplicate_name` for `network CHARGES` (position 2); `kind_changed_with_schedule` for `Network charges`; in the browser the message names *Network charges*. |
| 6 | `options unchanged` after submitting the form's own defaults. |
| 7 | Empty list stored; current price `0.18413`; tomorrow `0.21932`. |

Step 3a was added after the first run and run on a rebuilt instance with the
same data and the apexcharts-card module, behind the same proxy.

Cleanup was run at the end of the first run: Home Assistant and the proxy stopped, and
`/tmp/gep-demo` removed.

### Screenshots

Taken during this run with the proxy approach of
[docs/agents/demo-screenshots.md](../agents/demo-screenshots.md). No token was
used or is visible.

| Step | File | Shows |
|---|---|---|
| 1 | [01-options-menu.png](screenshots/01-options-menu.png) | Options menu with Data sources and Surcharges |
| 3 | [02-surcharge-list.png](screenshots/02-surcharge-list.png) | Description with the value timelines, name-only rows, the start of the list |
| 3a | [07-chart-card.png](screenshots/07-chart-card.png) | The chart card with the step at midnight where scheduled values take effect |
| 4 | [03-surcharge-dialog.png](screenshots/03-surcharge-dialog.png) | Row dialog: name, kind, unit-less value, absolute switch, scheduled values |
| 4 | [04-scheduled-value-dialog.png](screenshots/04-scheduled-value-dialog.png) | Nested dialog: date picker and value |
| 4 | [05-add-surcharge.png](screenshots/05-add-surcharge.png) | Adding a surcharge with the kind list open |
| 5 | [06-list-error.png](screenshots/06-list-error.png) | Error above the list for a rejected kind change |

## Awaiting operator verification

None: the whole demo needs no credentials. A run in another system language
(German) is covered by `tests/test_config_flow.py` and was not repeated in the
browser.
