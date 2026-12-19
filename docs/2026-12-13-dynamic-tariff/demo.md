# Dynamic tariff demo

Repeatable operator demonstration of the `dynamic-tariff` epic (US-01 to
US-08) against a **disposable** Home Assistant instance. Nothing here touches
an existing installation.

- **Starting revision of the epic:** `9430a14e275139a2b47166599d0cf456ea27e7c7`.
- **Revision demonstrated:** `284cab9` on `epic/dynamic-tariff` (the code at the
  end of the epic review, see [code-review.md](code-review.md)).
- Ticket reports with the detailed evidence are in [reports/](reports/).

## Prerequisites

- A checkout of this repository at the revision to test.
- The devcontainer environment (Home Assistant **2026.10.4**) with `curl`.
  The first start of a fresh Home Assistant installs missing core
  requirements while starting; if the web interface stays on "Loading...",
  stop and start Home Assistant once more.
- Outbound HTTPS access to `web-api.tp.entsoe.eu` and `github.com`, and a
  free port 8123.
- `ENTSOE_SECURITY_TOKEN` for the live steps (see the
  [README](../../README.md#get-an-entso-e-token)). Never print or paste it.
- A browser that reaches `http://localhost:8123`.

## Values defined once

```bash
export REPO=/workspaces/ha-grid-price
export DEMO=/tmp/eep-demo
export EEP_DEMO_DIR="$DEMO"                      # state of scripts/demo-drive
export EEP_DEMO_OFFLINE_FLAG="$DEMO/offline"     # while this file exists, HTTPS fails
cd "$REPO"
test -n "$ENTSOE_SECURITY_TOKEN" && echo "token present"
```

Every step assumes these variables and that you are in `$REPO`. Define this
helper once. It stops Home Assistant (look up its numeric PID with
`ps -eo pid,args | grep "[b]in/hass --config /tmp/eep-demo"` if your shell
forbids substitution) and starts it again with the outage switch available:

```bash
start_hass() {
  (cd "$DEMO" && PYTHONPATH="$REPO/scripts/demo-offline" setsid hass --config "$DEMO/config" \
     > "$DEMO/hass.log" 2>&1 < /dev/null &)
  until [ "$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8123/api/)" = 401 ]; do sleep 2; done
  sleep 20
}
stop_hass() { kill "$(ps -eo pid,args | grep '[b]in/hass --config /tmp/eep-demo' | awk '{print $1}' | head -1)"; sleep 10; }
```

And this small helper that drives the **options flow** through Home Assistant's
REST API, the calls the options dialog makes. Save it as `$DEMO/flow.py` after
step 0:

```python
import json, urllib.request

base = "http://localhost:8123"
tok = json.load(open("/tmp/eep-demo/auth.json"))["token"]


def call(method, path, body=None):
    req = urllib.request.Request(
        base + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read() or b"{}")


entry = [
    e
    for e in call("GET", "/api/config/config_entries/entry")
    if e["domain"] == "european_electricity_prices"
][0]["entry_id"]


def flow(step, *answers):
    f = call("POST", "/api/config/config_entries/options/flow", {"handler": entry})
    f = call(
        "POST",
        f"/api/config/config_entries/options/flow/{f['flow_id']}",
        {"next_step_id": step},
    )
    for answer in answers:
        f = call(
            "POST", f"/api/config/config_entries/options/flow/{f['flow_id']}", answer
        )
    return f


def current():
    s = call("GET", "/api/states/sensor.european_electricity_prices_current_price")
    return (
        s["state"],
        s["attributes"].get("day_ahead_price"),
        s["attributes"].get("surcharges"),
    )
```

Use it as `cd $DEMO && python - <<'EOF'` followed by `from flow import *`.

## Step 0 - Instance with apexcharts-card

```bash
rm -rf "$DEMO" && mkdir -p "$DEMO/config/www"
ln -s "$REPO/custom_components" "$DEMO/config/custom_components"
curl -sSL -o "$DEMO/config/www/apexcharts-card.js" \
  https://github.com/RomRider/apexcharts-card/releases/download/v3.0.0/apexcharts-card.js
```

Create `$DEMO/config/configuration.yaml`:

```yaml
frontend:
history:
logbook:
recorder:
logger:
  default: info
  logs:
    custom_components.european_electricity_prices: debug
lovelace:
  mode: yaml
  resources:
    - url: /local/apexcharts-card.js
      type: module
```

and `$DEMO/config/ui-lovelace.yaml`, which includes the example card
**verbatim**:

```yaml
title: Demo
views:
  - title: Prices
    cards:
      - !include /workspaces/ha-grid-price/examples/apexcharts-price-chart.yaml
```

```bash
start_hass
python scripts/demo-drive onboard
```

Expected: `onboarded`. Log in at `http://localhost:8123` as user `demo`,
password `demo`. The dashboard is at `http://localhost:8123/lovelace/0`.
After changing an included file, `touch "$DEMO/config/ui-lovelace.yaml"` and
reload the page.

## Step 1 - Live setup without surcharges (US-02 AC5, US-03 AC4)

```bash
python scripts/demo-drive setup
sleep 8
python scripts/demo-drive states
python scripts/demo-drive prices today
```

Expected: `type=create_entry`, then the nine entities with the English IDs
(`sensor.european_electricity_prices_current_price` and so on, as in the
README). With no surcharges every price equals the day-ahead price. In
**Developer tools > States** the current price has `day_ahead_price` equal to
its state and `surcharges: {}`, and the first record of
`sensor.european_electricity_prices_price_horizon`'s `prices` attribute is
`{start, end, price, day_ahead_price, surcharges: {}}`.

## Step 2 - The options menu and adding surcharges (US-01, US-04)

In **Settings > Devices & services > European Electricity Prices**, choose
**Configure** (the gear on the entry).

1. The menu shows only **Auction** and **Add surcharge**.
2. **Add surcharge > Fixed amount**. Name `Network charges`, amount `12`
   (ct/kWh). The form shows the unit and, under **Preview:**, a row named
   "Current price" with the day-ahead price plus 0.12. Submit.
3. Add `Stromsteuer`, fixed amount `2.05`. The preview shows day-ahead + 0.12
   + 0.0205.
4. Type `network CHARGES` as the name and submit: the name field shows
   "Another surcharge already has this name." Correct the name and submit.
5. Add `VAT`, **Percentage of the subtotal**, `1001`: the field shows "A
   percentage must be between -100 % and 1000 %." and the preview shows no
   price. Enter `19` and submit.

Check the result:

```bash
python scripts/demo-drive states | grep -E "current_price|refresh"
```

Expected: the current price is `(day_ahead + 0.12 + 0.0205) * 1.19`, rounded to
6 decimals, and `last_successful_refresh` is **unchanged** from step 1: the
reloads after each surcharge made no ENTSO-E request. The current price
attribute `surcharges` is `{Network charges: 0.12, Stromsteuer: 0.0205, VAT:
...}` in that order.

## Step 3 - Edit, reorder and remove (US-01)

1. **Configure > Edit surcharge**, pick `3. VAT`: the form opens prefilled
   with `19` and cannot change the kind. Submit unchanged.
2. Reorder and remove, with the flow API (the dialog calls the same steps):

   ```bash
   cd "$DEMO" && python - <<'EOF'
   import time
   from flow import *
   print(current())
   flow("reorder_surcharges", {"surcharge": "2", "position": 1}); time.sleep(5)
   print("VAT first", current())
   flow("reorder_surcharges", {"surcharge": "0", "position": 3}); time.sleep(5)
   print("VAT last", current())
   r = flow("remove_surcharge", {"surcharges": ["1"]})
   print(r["step_id"], r["description_placeholders"])      # confirm_remove, Stromsteuer
   call("POST", f"/api/config/config_entries/options/flow/{r['flow_id']}", {}); time.sleep(5)
   print("without Stromsteuer", current())
   EOF
   ```

Expected: with `VAT` first the tariff is `day_ahead * 1.19 + 0.12 + 0.0205`
(a different value: the order matters), moving it back restores the earlier
value, and the confirmation names `Stromsteuer`; afterwards the tariff is
`(day_ahead + 0.12) * 1.19`. Re-add Stromsteuer as in step 2 to continue.

## Step 4 - Sensors, records and the action (US-02, US-03)

```bash
python scripts/demo-drive prices today | head -2
```

and in **Developer tools > Actions**, call
`european_electricity_prices.get_prices` for today. Expected:

- the current, next, minimum, maximum and average sensors are the dynamic
  tariff; the average is `(average_day_ahead + 0.1405) * 1.19`;
- a record of the response and the same interval in the `prices` attribute are
  identical, e.g. `price: 0.339828, day_ahead_price: 0.14507, surcharges:
  {Network charges: 0.12, Stromsteuer: 0.0205, VAT: 0.054258}`;
- the `prices` attribute is not recorded in history (see the
  [T-04 report](reports/T-04.md)).

## Step 5 - The example card (US-05)

Reload `http://localhost:8123/lovelace/0`. Expected: a legend with "Day-ahead
price", "All surcharges" and "Dynamic tariff"; blue and orange stepped areas
stacked, with the orange ending on the black stepped line; the "Now" marker; the header
showing the current tariff in ct/kWh (for example 36.16 for 0.361558); the
header series does not add to the line. The Y axis has headroom above the line
(documented in the README).

## Step 6 - The generated card (US-06)

In **Developer tools > Actions** call
`european_electricity_prices.get_chart_card` with the entry. Copy the `card`
text into `$DEMO/generated-card.yaml`, change the include in
`ui-lovelace.yaml` to `!include /tmp/eep-demo/generated-card.yaml`, `touch`
the dashboard file and reload. Expected: one stepped area per surcharge, named
after it, in the order they are applied, plus the day-ahead area and the line.
Try a surcharge named `Netz "Nord": 12\` (add it as in step 2): the card is
valid YAML and its area shows 12 ct/kWh.

## Step 7 - Outage, negative prices and recovery (US-02, US-05)

```bash
stop_hass
python scripts/demo-seed-cache negative && touch "$EEP_DEMO_OFFLINE_FLAG"
start_hass
python scripts/demo-drive states | grep -E "current|minimum|maximum|average|refresh"
```

Expected: `refresh_status` is `error` with `communication`, the cache serves
synthetic prices, and the minimum tariff is `0.083895` with the three
surcharges (day-ahead `-0.07`: `(-0.07 + 0.12 + 0.0205) * 1.19`). The
dashboard card shows the negative day-ahead prices in red below zero and the
orange surcharges stacked on them, ending on the line, never above it.

Change a surcharge while ENTSO-E is unreachable:

```bash
cd "$DEMO" && python - <<'EOF'
import time
from flow import *
print(current())
r = flow("remove_surcharge", {"surcharges": ["1"]})
call("POST", f"/api/config/config_entries/options/flow/{r['flow_id']}", {}); time.sleep(6)
print(current())
EOF
```

Expected: the tariff is recalculated from the cache (`(day_ahead + 0.12) *
1.19`) although the outage continues. Right after the reload,
`refresh_status` shows `pending` until the next retry, because the retry
backoff of the outage still applies.

## Step 8 - Damaged options and recovery (shared requirements)

```bash
stop_hass
python - <<'EOF'
import json
p = "/tmp/eep-demo/config/.storage/core.config_entries"
d = json.load(open(p))
for e in d["data"]["entries"]:
    if e["domain"] == "european_electricity_prices":
        e["options"]["surcharges"][0]["name"] = ""
json.dump(d, open(p, "w"))
EOF
start_hass
cd "$DEMO" && python - <<'EOF'
from flow import *
e = [x for x in call("GET", "/api/config/config_entries/entry") if x["domain"] == "european_electricity_prices"][0]
print(e["state"], e.get("reason"))
f = call("POST", "/api/config/config_entries/options/flow", {"handler": entry})
print(f["menu_options"])
f = call("POST", f"/api/config/config_entries/options/flow/{f['flow_id']}", {"next_step_id": "add_surcharge"})
f = call("POST", f"/api/config/config_entries/options/flow/{f['flow_id']}", {"kind": "fixed"})
print(call("POST", f"/api/config/config_entries/options/flow/{f['flow_id']}", {"name": "Network charges", "value": 12})["type"])
import time; time.sleep(8)
e = [x for x in call("GET", "/api/config/config_entries/entry") if x["domain"] == "european_electricity_prices"][0]
print(e["state"]); print(current())
EOF
```

Expected: `setup_error` with "The stored surcharges are invalid (empty_name@0)",
no entities and no request; the menu offers `['auction', 'add_surcharge']`;
after adding one surcharge the entry is `loaded` and the damaged list is
gone.

## Step 9 - German (US-07, US-08 AC5)

```bash
stop_hass
rm -f "$EEP_DEMO_OFFLINE_FLAG"
```

Add to `$DEMO/config/configuration.yaml` the lines `homeassistant:` and
`  language: de`, then:

```bash
start_hass
python scripts/demo-drive states | head -3     # existing entities keep their English IDs
python scripts/demo-drive remove
python scripts/demo-drive setup && sleep 8
python scripts/demo-drive states
```

Expected: the existing entities keep their English IDs on the German system;
after removing and adding the entry, the new entities have German names and
IDs: `sensor.european_electricity_prices_aktueller_preis`,
`..._nachster_preis`, `..._tiefstpreis_heute`, `..._hochstpreis_heute`,
`..._durchschnittspreis_heute`, `..._preishorizont`, `..._aktualisierungsstatus`,
`binary_sensor.european_electricity_prices_daten_fur_morgen_verfugbar`.

In the browser set the profile language to Deutsch (or, for a quick check,
run `localStorage.setItem('selectedLanguage','"de"')` in the page console and
reload) and open **Konfigurieren**: the menu, the kinds ("Fester Betrag
(ct/kWh)", "Prozentsatz des Day-Ahead-Preises", "Prozentsatz der
Zwischensumme (zum Beispiel Umsatzsteuer)") and the descriptions are German.

## Cleanup

```bash
stop_hass
rm -rf "$DEMO"
```

In the browser remove the `selectedLanguage` local storage entry if you set
it.

## Recorded run

Tested on revision `284cab9`, in the devcontainer, with the integrated browser
and the operator's live ENTSO-E token (never printed). Screenshots are stored
in [screenshots/](screenshots/) and listed below. The values in the table were
also read from the page's accessibility snapshots and from the commands'
output. The screenshots were taken in a second run of the same steps on the
same code (only documentation and the README's minimum apexcharts-card version
changed in between): the numbers in them differ from the first run because the
day-ahead prices move every 15 minutes and the second run was a fresh
installation.

### Screenshots

How they were captured: the browser tool runs on the machine that shows
Home Assistant, not in the workspace, and can only reach the forwarded port
8123. A small reverse proxy on 8123 forwarded everything (including
websockets) to Home Assistant on port 8125 and accepted `POST /__shot/<name>`
with a base64 PNG from the page, which the screenshot script produced with
`page.screenshot()`. The proxy and the helper were demo-only files in `/tmp`
and are deleted.

| Step | Screenshot | Shows |
|---|---|---|
| 2 | [01](screenshots/01-options-menu-without-surcharges.png) | Menu with only Auction and Add surcharge |
| 2 | [02](screenshots/02-add-fixed-surcharge-with-preview.png) | Fixed amount form, unit `ct/kWh`, preview "Current price 0.28349 EUR/kWh" |
| 2 | [03](screenshots/03-duplicate-name-error.png) | "Another surcharge already has this name." |
| 2 | [04](screenshots/04-options-menu-with-surcharges.png) | All five menu entries |
| 2 | [05](screenshots/05-add-surcharge-kind.png) | Kind selector with its description |
| 2 | [06](screenshots/06-percentage-out-of-range-error.png) | 1001 % rejected on the field, no preview |
| 2 | [07](screenshots/07-vat-preview.png) | VAT 19 % with the preview |
| 5 | [08](screenshots/08-example-card-with-surcharges.png) | Example card with three surcharges, header 26.88 ct/kWh; the uncached hours 08:00-11:00 stay empty |
| 6 | [09](screenshots/09-generated-card-one-area-per-surcharge.png) | Generated card, one area per surcharge, including `Netz "Nord": 12\`, header 38.88 ct/kWh |
| 7 | [10](screenshots/10-example-card-negative-prices-with-surcharges.png) | Outage, negative day-ahead prices (red), surcharges stacked on them and ending on the line, header 10.30 ct/kWh |
| 7 | [11](screenshots/11-example-card-negative-prices-no-surcharges.png) | The same prices without surcharges: the line follows the blue and red area, header -5.39 ct/kWh |
| 9 | [12](screenshots/12-german-options-menu.png), [13](screenshots/13-german-add-surcharge-kinds.png), [14](screenshots/14-german-add-surcharge-with-preview.png) | German menu, kinds and form; preview "Aktueller Preis 0,29962 EUR/kWh" |

**Chart screenshots 08 to 11 were taken again on 2026-12-19** after the chart
changed from stacked columns to stepped areas, so that the surcharges end on
the tariff line when the day-ahead price is negative. They come from a fresh
instance set up as in step 0 (apexcharts-card v3.0.0) with the three
surcharges of step 2, `image_upload:` added to the configuration so that the
browser could store full-size `page.screenshot()` captures in the instance.
ENTSO-E had no prices for that day (`no_data`), so the cache was seeded
offline as in step 7: `demo-seed-cache gap` for 08 and 09 (synthetic prices,
08:00-11:00 Berlin missing today), `demo-seed-cache negative` for 10 and 11.
Readings: 08 current price 0.268773 = (0.08536 + 0.1405) × 1.19; 09 with
`Netz "Nord": 12\` added last, 0.388773; 10 after removing it, 0.10303 with
the minimum tariff 0.083895 of step 7; 11 without surcharges, -0.05392.

One capture (shot 10) had to be redone in the first run. The first version showed the header
with the surcharges (37.19 ct/kWh) but a chart without the orange column. The
`prices` attribute read through the API was correct, including after another
restart, and a fresh page load after the restart drew the correct chart, so
this was a stale chart in the browser (apexcharts-card caches data in the
browser), not a wrong attribute. It is the same effect as the stale header
noted below.

| Step | Result |
|---|---|
| 0 | Instance started (a second start was needed once on a very first boot, see prerequisites), onboarded |
| 1 | Entities as before; current price 0.16333 = `day_ahead_price`, `surcharges: {}`; first record `{price: 0.18555, day_ahead_price: 0.18555, surcharges: {}}` |
| 2 | Menu showed only Auction and Add surcharge. Previews: 0.30383 for day-ahead 0.16333 + 12 ct + 2.05 ct. Range error shown on the field with no price. Final current price 0.361558 = (0.16333 + 0.12 + 0.0205) × 1.19 (hand calculation 0.361558); `last_successful_refresh` unchanged (no ENTSO-E request); `surcharges` `{Network charges: 0.12, Stromsteuer: 0.0205, VAT: 0.057728}` |
| 3 | Edit form prefilled with 19. VAT first: 0.334863 (hand 0.334863); VAT last again 0.361558; confirmation named Stromsteuer; afterwards 0.337163 (hand 0.337163). Average with three surcharges 0.341171 = (0.146198 + 0.1405) × 1.19 |
| 4 | `get_prices` record equals the `prices` attribute record (192 records): `{price: 0.339828, day_ahead_price: 0.14507, surcharges: {Network charges: 0.12, Stromsteuer: 0.0205, VAT: 0.054258}}` |
| 5 | Legend "Day-ahead price, All surcharges, Dynamic tariff", header 36.16 ct/kWh, stacked columns with the line on top, Y axis to 120 for data up to about 51 ct/kWh |
| 6 | Verified in the T-08 run (the same revision of the generator): 5 series including `Netz "Nord": 12\`, header 35.48 ct/kWh. Not repeated in this run |
| 7 | Offline: `error` / `communication`, minimum tariff 0.083895 as expected. A surcharge removal during the outage gave 0.334235 (hand 0.334235) from the cache; `refresh_status` showed `pending` after the reload |
| 8 | `setup_error`, "The stored surcharges are invalid (empty_name@0)". Menu `['auction', 'add_surcharge']`. After adding one surcharge: `loaded`, current price 0.28087 = 0.16087 + 0.12 |
| 9 | Existing entities kept English IDs on a German system; after remove and add: German IDs as listed. German dialog: title "Optionen", kinds and descriptions in German |

Observations:

- **One unexplained message.** In the first UI edit of `VAT` (three
  surcharges), after typing the out-of-range value 1001 and then 19, saving
  showed "Another surcharge already has this name." on the name field. It did
  not recur: in the dialog with two surcharges, once unchanged and once with
  the same 1001-then-19 typing, and through the flow API with a preview
  request in between and with all three surcharges, saving worked every time.
  The cause was not found. If it happens, close the dialog and open **Edit
  surcharge** again.
- Step 6 was verified in the T-08 run on a different instance; this run did
  not repeat it. Step 7's chart rendering with negative prices was verified in
  the T-07 run.
- The browser caches chart data, so the card header can show the previous
  value until a full page reload.

## Awaiting operator verification

- Whether Home Assistant offers **Configure** for an entry that failed to set
  up (step 8 used the same API as the dialog).
- Native-speaker review of the German texts.
- The proxy setup used for the screenshots is not part of the guide's
  commands; the guide itself needs none.
