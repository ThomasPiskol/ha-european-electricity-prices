# Whole-epic code review

Epic: `rename-european-electricity-prices`; plan in [tickets.md](tickets.md).

- **Method:** the `code-review` skill, two read-only reviews (Standards, Spec)
  of `git diff 8dba42d...HEAD` at `723aee4`, the epic's starting commit to the
  tip at the time of review. The stories, plan, ticket files, reports, ADRs 0004
  and 0005, `AGENTS.md`, `CONTRIBUTING.md`, `docs/agents/*`, the glossary,
  `.ruff.toml`, the Conventional Commits and TDD guides and the skill's smell
  baseline were supplied. The plan's fixed point `8dba42d5` does not resolve;
  the commit is `8dba42d`, and the plan was corrected.
- **Checks after the fixes (`9e9c565`):** 157 tests passed; `ruff check .` and
  `ruff format . --check` clean; leftover-name check prints nothing.
- **Outcome:** no logic bug and no secret in the diff. One finding changed
  behavior (entry title, S-1) and was fixed with the maintainer's decision. The
  rest were record corrections, accepted deviations or rejected.

## Spec axis

| ID | Finding | Resolution |
| --- | --- | --- |
| S-1 | US-01.1: "its config entry and device use that name". The entry title was still `DE-LU day-ahead prices`, and no test asserted the entry's domain and title (US-01 suggested evidence). | **Fixed in `9e9c565`.** Maintainer decision: the entry is titled `European Electricity Prices`. The config-flow test asserts the title and the entry domain. The abort text keeps "DE-LU day-ahead prices are already configured", which describes the zone. |
| S-2 | `063c4d0` (drops the `monetary` device class) changes a sensor attribute, which the stories rule out of scope, without a ticket or plan row. | **Accepted, recorded.** Requested by the maintainer to fix a Home Assistant validation warning; added to the [approval record](tickets.md#approval-record). `device_class` was invalid with `measurement`; the unit and state class are unchanged. The Energy-dashboard claim holds: Home Assistant's energy validation checks only the `EUR/kWh` unit, not the device class. |
| S-3 | `386cf12` made tests derive the domain from `DOMAIN`, against T-01 criterion 3. | **Resolved in `723aee4`** and documented in the T-01 report; `test_sensor.py` deliberately keeps `domain=DOMAIN`. |
| S-4 | The integration record was stale (T-01 at `99aa7c2` with 155 tests, no rows for the later commits). | **Fixed.** Rows updated and a follow-up row added. |
| S-5 | `reports/T-04.md` called the monetary warning pre-existing and untouched by the epic. | **Fixed.** The report now points to `063c4d0`. |
| S-6 | Report claims about untracked evidence (red run, mutation check, live results, icon alpha checks, backup) cannot be verified from the repository. | **Accepted.** They are operator evidence recorded in reports; the demo repeats the live, icon and repository checks at a recorded revision. |
| S-7 | T-04 criterion 1 was vacuous: `config/.storage` never held a `grid_price` entry. | **Accepted.** The ticket allows "nothing to remove"; the report states it. T-04 also created an owner account (`demo`) in the untracked dev `config/`. |

## Standards axis

No secrets or token-bearing URLs; commit subjects follow
`<gitmoji> <type>(<scope>): <subject>`; the old name remains only where the
leftover-name check excludes it.

| ID | Finding | Resolution |
| --- | --- | --- |
| ST-1 | `063c4d0` outside the approved plan; no integration-record row. | **Fixed** with S-2 (approval record and row). |
| ST-2 | Stale integration record. | **Fixed** with S-4. |
| ST-3 | `128aae7` was `🎨 feat(brand)`; the documented mapping pairs `feat` with ✨. | **Fixed.** The commit was unpushed, so its message was reworded to `✨ feat(brand)`; the rebase renamed the later commits and this epic's documents quote the new SHAs. |
| ST-4 | The glossary describes surcharges and tariff comparison, which the README ("read-only", no bills) does not yet offer. | **Accepted.** The glossary change was part of the approved stories (`60d647c`) and states the project's direction; the README describes what exists today. |
| ST-5 | Test history flip-flop (`386cf12` then `723aee4`). | **Accepted**, documented (S-3). |
| ST-6 | `test_price_sensors_pass_home_assistants_class_validation` relied on Home Assistant's warning text. | **Fixed in `9e9c565`.** It now asserts the missing `device_class`, the `measurement` state class and the unit; the log text check is only a secondary guard. |
| ST-7 | Possible Mysterious Name: `ElectricityPricesSensor`. | **Rejected.** T-01 criterion 2 names this identifier; sibling classes (`NextPriceSensor`) are not renamed because they never carried the prefix. |
| ST-8 | Possible Duplicated Code: the long `ElectricityPrices*` prefix repeats across files. | **Rejected.** The prefix is required by the stories; the old prefix repeated equally. |
| ST-9 | T-05's `Status:` was `resolved (…awaiting operator verification…)`; `docs/agents/issue-tracker.md` allows only `open`, `claimed` or `resolved`. | **Fixed.** The status was set to `claimed` with the caveat in the ticket's `## Comments` section, and became `resolved` once the maintainer confirmed the icon in the UI. |
| ST-10 | T-05 had no `reports/T-05.md`, although `tickets.md` requires each ticket to be committed with its report. | **Fixed.** [reports/T-05.md](reports/T-05.md) added; the review and demo stay at the epic root as the plan names them. |
