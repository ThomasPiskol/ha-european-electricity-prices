# T-04 - Clean development instance

Status: claimed (criterion 3 awaiting operator verification, see
[report](../reports/T-04.md))
Epic: `rename-european-electricity-prices`; plan, dependency graph and
integration record in [tickets.md](../tickets.md).

**Stories:** US-04.
**Prerequisites:** T-01.
**Outcome:** The development Home Assistant runs the renamed integration with
no leftovers from `grid_price`.
**Kind:** untracked environment state; no repository change other than the
report.

## Acceptance criteria

1. With Home Assistant stopped, `grid_price` config entries, devices,
   entities, restore states and the `grid_price.*` storage cache are removed
   from `config/.storage`; a backup is kept in the session workspace until the
   ticket is verified.
2. The stale ignored `custom_components/grid_price/` directory (bytecode only,
   left behind by the move) is removed so Home Assistant cannot see it.
3. After `scripts/develop`, the integration is added as **European Electricity
   Prices** with the devcontainer's security token (passed without printing),
   and the current price, price horizon and
   `european_electricity_prices.get_prices` action return data.

## Verification evidence

No `grid_price` match in `config/.storage` and no old-domain warning in a fresh
`config/home-assistant.log`; entity states and the action response checked
through the API or `scripts/demo-drive`, with output redacted of any token.
If live ENTSO-E access is unavailable, record criterion 3 as awaiting operator
verification.
