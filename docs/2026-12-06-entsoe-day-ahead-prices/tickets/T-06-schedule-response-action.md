# T-06 - Expose cached schedules through a response action

Status: resolved
Epic: `entsoe-day-ahead-prices`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-04.
**Prerequisites:** T-04.
**Outcome:** Automations can retrieve today's or tomorrow's verified schedule
through an explicit, documented Home Assistant response contract.
**Kind:** code.

## Acceptance criteria

1. Register `grid_price.get_prices`, requiring `config_entry_id` and `day`
   (`today`/`tomorrow`), with JSON-serializable response data and `services.yaml`
   descriptions. Validate that the entry belongs to this integration and is
   loaded; no implicit fallback target.
2. Response fields:
   `zone`, `delivery_date`, `timezone`, `currency`, `unit`, `status`,
   `refresh_status`, `last_successful_refresh`, `error_category`, `intervals`.
   Zone is `DE_LU`; timezone is `Europe/Berlin`; unit is source-currency/kWh.
   Each interval contains UTC ISO 8601 `start`, `end` and a finite numeric
   `price`, sorted by start with half-open semantics.
3. `status` is `complete`, `partial` or `no_data`; no_data requires a valid
   explicit upstream no-matching-data outcome for that day.
   `refresh_status` is `ok`, `pending` or `error` and `error_category` uses
   the shared vocabulary in [tickets.md](../tickets.md), matching the T-04
   health entities; last-success/error category
   may be null when no such event exists. Failed refresh can accompany a
   usable cached schedule, never a fabricated successful retrieval.
4. Invalid/unloaded targets, invalid days or lack of a usable day snapshot
   following retrieval failure raise explicit translated action errors.
5. Use cache only. Repeated action calls never initiate upstream traffic.
   Register independently of loaded entries so missing/unloaded entry errors
   are meaningful and automations remain describable.

## TDD behaviors and concrete evidence

Public seam: registered Home Assistant service/action call with response.

- Assert complete response shape and literal UTC/price values, including
  negative amounts and midnight date selection.
- Explicit no-data yields empty intervals with no_data status; partial
  published coverage yields only verified intervals with partial status.
- Offline restored data returns error refresh health and original last-success
  time, not an empty success fallback.
- Wrong/missing/unloaded entry and invalid day raise explicit errors.
  Repeated valid calls leave request count unchanged; marker token is absent
  from all response/error/log data.

Run `python -m pytest -q tests/test_services.py tests/test_refresh.py`
plus Ruff. Repeat on the integrated result.

**Expected files:** services module/registration, `services.yaml`, constants/
English text and `tests/test_services.py`.
