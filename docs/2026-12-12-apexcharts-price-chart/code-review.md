# Whole-epic code review

Epic: `apexcharts-price-chart`. No ticket plan; see the
[approval record](user-stories.md#approval-record).

- **Method:** the `code-review` skill, two read-only reviews (Standards, Spec)
  of `git diff 0dc1da9...HEAD` at `c8e8f69`, the recorded starting commit to
  the tip. Standards sources: `AGENTS.md`, `CONTRIBUTING.md`, `docs/agents/*`,
  `docs/GLOSSARY.md`, `docs/adr/*`, `.ruff.toml`, the Conventional Commits
  guide and the skill's smell baseline. Spec sources:
  [user stories](user-stories.md), [ADR 0004](../adr/0004-expose-price-schedule-on-price-horizon-sensor.md),
  the glossary and [demo.md](demo.md).
- **Checks at `c8e8f69`:** 155 tests passed; `ruff check .` clean.
- **Outcome:** no logic bug and no hard violation of a documented standard.
  One spec finding was refuted, two are accepted, and the ct/kWh default is
  recorded as an approved amendment of US-03 AC4.

## Spec axis

| ID | Finding | Resolution |
| --- | --- | --- |
| S-1 | US-01's suggested evidence ("sensor tests with a frozen clock for the complete, partial, gap, `no_data`, empty and midnight-rollover cases") was reported as missing the empty and rollover cases. | **Refuted.** `tests/test_sensor.py` covers them: `test_price_horizon_without_any_cached_interval` (empty and `no_data`), `test_price_horizon_rolls_over_at_berlin_midnight_offline`, `test_price_horizon_stops_at_a_gap_but_lists_later_intervals`, and partial days in `test_partial_day_has_no_statistics_and_a_gap_has_no_next_price`. |
| S-2 | `price_horizon` follows contiguous intervals across every cached schedule, not only today's and tomorrow's, so the horizon could run past tomorrow (US-01 AC2). | **Accepted.** AC2 defines the horizon by contiguity only, and the coordinator and price cache keep only today's and tomorrow's delivery days, so no later interval can be cached. |
| S-3 | The card places each column at `p.start` and ignores `p.end` and the horizon (US-03 AC1). | **Accepted.** A column per interval start is how apexcharts-card draws a price schedule; missing intervals stay missing columns. Demo Steps 1-3 show both days, the "Now" marker and a gap without zero columns. |
| S-4 | US-03 AC4 asks the README to explain "how to show ct/kWh instead of EUR/kWh", but `304cf2d` made ct/kWh the card's default, and the README now explains the switch to EUR/kWh. | **Amendment approved**, recorded in the [approval record](user-stories.md#approval-record). The demo repeated the live and negative-price checkpoints with the ct/kWh card. |
| S-5 | Not in the stories: the client fix for ENTSO-E's new no-data wording (`17a573a`) and the devcontainer frontend requirement (`c8e8f69`). | Recorded in the approval record. The fix was a defect found by the demo; the tooling change does not affect operators. |

## Standards axis

No documented-standard violation. The frontend pin follows `CONTRIBUTING.md`,
and commit subjects follow Conventional Commits.

| ID | Finding | Resolution |
| --- | --- | --- |
| ST-1 | Possible Message Chains / Feature Envy: `price_horizon` builds a start-time map over all schedules and walks `starts.get(current.end)`, reaching into schedule internals. | Deferred. Judgement call; the helper sits with the other schedule queries in `price_stats.py`, which is that module's purpose. |
| ST-2 | `interval_data` replaces the serializer local to `services.py`, so the action and the sensor share one. | No action: removes duplication. |
