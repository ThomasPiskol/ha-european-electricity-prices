# Demo screenshots

Every epic demo needs screenshots of its UI steps (see `AGENTS.md`). The VS Code
browser tools can look at a page, but cannot write a file into the workspace:
`screenshotPage` only returns the image to the agent, and the browser runs on
the operator's machine, not in the dev container. This page describes the
approach that works and was checked on 2026-12-19.

## Constraints

- Only forwarded ports reach the container. Port 8123 is forwarded; the browser
  opens `http://localhost:8123`.
- `runPlaywrightCode` runs Playwright against the shared page. Its `page`
  object can take a screenshot (`page.screenshot()` returns a buffer) and run
  JavaScript in the page with `page.evaluate`, which can `fetch` the forwarded
  origin.
- Pages opened by an agent use an isolated session. The page for the demo can
  be opened with `openBrowserPage` (use `forceNew`); the operator need not
  share a tab.
- Home Assistant 2026.10 keeps the HTTP port in `<config>/.storage/http`
  (`data.stable.server_port`), not in `configuration.yaml`. Stop Home Assistant
  before editing it.

## Approach

1. Run Home Assistant on port **8125** and
   [`scripts/demo-screenshot-proxy`](../../scripts/demo-screenshot-proxy) on
   **8123**. The proxy forwards everything, including websockets, and accepts
   `POST /__shot/<name>` with a base64 PNG, which it saves as
   `$GEP_SHOT_DIR/<name>.png` (default `/tmp/gep-shots`). Set the port once in
   the disposable config, after the first start and before the next:

   ```bash
   kill <hass pid>        # then edit "server_port": 8123 -> 8125 in
                          # $DEMO/config/.storage/http with the edit tool
   start_hass             # from the demo; waits on port 8125 when you adapt it
   setsid scripts/demo-screenshot-proxy > "$DEMO/proxy.log" 2>&1 < /dev/null &
   curl -s -o /dev/null -w '%{http_code}\n' http://localhost:8123/api/   # 401
   ```

   Point `scripts/demo-drive` at the proxy or at Home Assistant directly with
   `GEP_DEMO_URL`; both work. Check that something else does not hold 8123
   (`ss -ltnp | grep 812`): if Home Assistant still owns it, the proxy
   cannot bind and `POST /__shot/...` answers `404: Not Found`.
2. Open the page and sign in (the demo user is `demo` / `demo`), then capture a
   screenshot after each UI step with `runPlaywrightCode`:

   ```js
   const png = await page.screenshot();            // or { fullPage: true }
   const b64 = png.toString('base64');
   return await page.evaluate(
     async ([name, data]) =>
       (await fetch('/__shot/' + name, { method: 'POST', body: data })).text(),
     ['01-setup-data-sources', b64],
   );   // -> "saved 01-setup-data-sources <bytes>"
   ```

   Use a `selector`-scoped `page.locator(...).screenshot()` for a dialog or a
   card. Use `readPage` or the page snapshot to drive and verify the steps,
   and `screenshotPage` to look at the result yourself.
3. Name files `NN-<what-it-shows>.png` in demo order. Copy them from
   `/tmp/gep-shots` to `docs/<epic>/screenshots/`, check each one visually, and
   confirm no token or other secret is visible (type tokens through the helper,
   never into a visible field, or use the invalid-token case).
4. List every screenshot in the demo's **Recorded run** table: step, file link
   and what it shows. Record that they were taken with this approach.
5. Clean up: stop the proxy and Home Assistant with `kill <pid>`, and delete
   `/tmp/gep-shots` and the demo directory.

## Checked

On 2026-12-19, with the proxy on 8123 and Home Assistant on 8125,
`runPlaywrightCode` took a screenshot of the Home Assistant login page and
posted it: the proxy answered `saved 00-test 32851` and the file is a valid
PNG. Posting before Home Assistant had moved to 8125 failed with
`404: Not Found`, because Home Assistant itself still held port 8123.
