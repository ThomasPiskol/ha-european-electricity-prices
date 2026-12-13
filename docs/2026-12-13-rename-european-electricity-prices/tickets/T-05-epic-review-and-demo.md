# T-05 - Epic review and demo

Status: resolved
Epic: `rename-european-electricity-prices`; plan, dependency graph and
integration record in [tickets.md](../tickets.md).

**Stories:** all.
**Prerequisites:** T-02, T-03, T-04.
**Outcome:** The integrated rename is reviewed against the stories and
standards and demonstrated from a clean start.
**Kind:** review and demo.

## Acceptance criteria

1. `code-review` runs on the range from `8dba42d` to the epic head, with
   [user-stories.md](../user-stories.md), [tickets.md](../tickets.md) and the
   ticket files supplied explicitly; findings and resolutions are recorded in
   `code-review.md`, and fixes are committed and verified.
2. `demo.md` covers adding the integration under the new name, the new entity
   IDs, the `get_prices` action, the example card, the new icon and the
   repository URL, with expected results, cleanup steps and the tested
   revision. Steps needing the live token or a browser are marked as awaiting
   operator verification if they cannot be run.
3. Final checks pass and the leftover-name check prints nothing.

## Comments

- 2026-12-13: review and demo are done ([report](../reports/T-05.md)). The
  card rendering was confirmed from the maintainer's screenshots.
- 2026-12-13: the maintainer's screenshot of Settings > Devices & services
  shows the new icon on the **European Electricity Prices** integration card,
  which was the last open browser check. The ticket is `resolved`.
