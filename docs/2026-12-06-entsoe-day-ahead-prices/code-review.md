# Whole-epic code review

Epic: `entsoe-day-ahead-prices`. Ticket: [T-09](tickets/T-09-epic-review-demo.md).

- **Method:** the `code-review` skill, two read-only reviews (Standards, Spec)
  of `git diff 5bf504a...HEAD` at `5f4b5a6` (the recorded actual integration
  starting commit to the tip before T-09). Standards sources: `AGENTS.md`,
  `CONTRIBUTING.md`, `docs/agents/*`, `docs/GLOSSARY.md`, `docs/adr/*`, Ruff
  and pytest configuration, plus the smell baseline of the skill. Spec sources:
  [user stories](user-stories.md), [tickets](tickets.md) and `tickets/T-01` to
  `T-08`, [research](research.md), ADRs 0001 to 0003 and the T-xx reports.
- **Baseline before review:** 141 tests passed; `ruff check` and
  `ruff format --check` clean.
- **Outcome:** no logic bug and no hard violation of a documented standard. One
  spec gap was fixed; the remaining findings are documented decisions, traceability
  and judgement-call refactorings, none of which change operator-visible behavior.

## Spec axis

| ID | Finding | Resolution |
| --- | --- | --- |
| S-1 | The implementation follows ADR 0002 (explicit SDAC/EXAA auction, per-auction request filter) and ADR 0003 (refresh around the expected publication time, complete days never refetched on a timer). These supersede the as-approved wording of US-01 AC1 (no auction choice), US-02 AC8 ("do not apply an unverified classification-position filter") and US-05 AC2 / T-04 AC4 ("independent of a fixed publication hour", hourly refresh). The stories and tickets were never amended. Consequences: corrections to an already complete day arrive only on reload or restart (US-02 AC7), and tomorrow before publication yields an action error rather than `no_data` (US-04 AC3). | **Traceability restored; operator confirmed the deviations on 2026-12-12.** Approval-record notes added to [tickets.md](tickets.md) and [user-stories.md](user-stories.md); the original criteria text is kept as approved. The behavior is documented in the README (refresh, cache, troubleshooting) and ADRs, and is verified live in [demo.md](demo.md). No scope change was made by this review. |
| S-2 | Before about 13:00 Berlin the action fails instead of returning `no_data`, so "not published yet" cannot be told apart from "never fetched". Side effect of S-1. | Accepted under ADR 0003. README states it (action fails when nothing is cached for the day; tomorrow-off is not a failure) and demo Step 6 covers it. Revisit only if the operator rejects ADR 0003. |
| S-3 | US-01 AC1: the flow should explain where to obtain ENTSO-E API access. The setup description only asked for a token. | **Fixed** in `98dbdfa`: the setup and re-authentication descriptions say how API access is requested and where the token is generated. The first version embedded a URL in the translation, which hassfest rejected when re-run on the integrated result; `a0bb22f` supplies the link through `description_placeholders` and adds a test for both forms. |
| S-4 | Auction selection (config flow selector, options flow, `auction` attribute, per-auction cache) is not in the approved stories. | Same as S-1: ADR 0002, documented in README and demo. |

Reviewed and clean: Berlin delivery-day windows and DST, validity versus
refresh health (a restored timestamp never counts as a refresh), shared backoff
and `Retry-After`, authentication stopping retries and starting
re-authentication, token handling (never logged; exceptions raised `from None`),
response-action shape (T-06 AC2), cache validation and removal, availability,
packaging and `scripts/live-check`.

## Standards axis

No documented-standard violation. CONTRIBUTING test constraints (local-only
sockets, EUR/wrong-currency cache tests) and the `AGENTS.md` secret rules are
met. All items below are judgement calls from the smell baseline or the
glossary, and none is a defect.

| ID | Finding | Resolution |
| --- | --- | --- |
| ST-1 | Glossary drift in identifiers/strings: `market_id` (`entity.py`) holds the bidding-zone EIC; "market identity"/"market-day" wording (`config_flow.py`, `price_cache.py`, `price_models.py`); `RefreshStatus`/"Refresh status" versus the glossary's "Refresh health"; `GridPriceSensor` is the current-price sensor. | Deferred. Renaming `RefreshStatus` and the `sensor.refresh_status` entity would change an operator-visible name and documented entity ID; the internal renames are cosmetic. Recommend a follow-up ticket if the glossary should win. |
| ST-2 | Duplicated Code: the Berlin delivery-day window (`datetime.combine(day, time.min, tz).astimezone(UTC)`) and `now.astimezone(DE_LU.timezone).date()` recur in `price_cache.py`, `price_client.py`, `config_flow.py`, `price_stats.py`, `coordinator.py`, `refresh.py`, `services.py`; contiguity check duplicated in `price_cache.py` and `price_client.py`; `services.py` re-implements `price_stats._delivery_day`. | Deferred. Behavior is covered by tests and consistent; extracting a `day_bounds` helper is a pure refactoring suited to a follow-up. |
| ST-3 | Repeated Switches / Feature Envy / Data Clumps: `is Auction.SDAC` switches in `price_models.py`; two exception-to-category maps (`config_flow.py`, `refresh._CLASSIFICATION`); `RetryState` fields mutated from `coordinator.py`; `(self.coordinator.data or (), dt_util.utcnow())` repeated in entities. | Deferred as above. |
| ST-4 | Speculative Generality: `GridPriceData.client` and `.integration` have no readers; `EntsoePriceClient.async_fetch`/`MAX_DELIVERY_DAYS` serve only the config flow. | Deferred; template leftovers with no runtime effect. |
| ST-5 | Divergent Change: `price_client.py` mixes error taxonomy, `Retry-After`, HTTP and XML decoding. | Deferred. |
| ST-6 | `scripts/live-check` repeats constants of `price_client.py`. | Kept deliberately: it is a standalone operator script that must not import the integration. |

The new `scripts/demo-drive` and `scripts/demo-offline` helpers were added by
T-09 after this review's diff range and are covered by `ruff check .`.

## Corrective commits and evidence

| Commit | Purpose |
| --- | --- |
| `98dbdfa` | S-3: config-flow text explaining ENTSO-E API access. |
| `1707a7b` | Demo helpers (`scripts/demo-drive`, `scripts/demo-offline`). |
| `a0bb22f` | S-3 follow-up: link passed as a description placeholder (hassfest), with a test. |

The only behavioral change is the form's `description_placeholders`. The test
`test_token_forms_link_to_the_transparency_platform` covers both the setup and
re-authentication steps; it was written after the change rather than first.
