# T-06 - Preview the dynamic tariff while editing

Status: resolved
Epic: `dynamic-tariff`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-04.
**Prerequisites:** T-05.
**Outcome:** While adding or editing a surcharge, the operator sees what the
current dynamic tariff would be.
**Kind:** code.

## Acceptance criteria

1. **Feasibility check first.** Check in the devcontainer frontend whether
   Home Assistant's generic flow preview renders for this integration's
   options flow. Record the result, with a screenshot, in the report.
2. **If the preview renders:**
   - The add and edit forms declare a preview.
   - The integration registers a `<domain>/start_preview` websocket command.
   - The command calculates the current interval's dynamic tariff from:
     - the saved surcharges;
     - the surcharge being added, appended at the end;
     - or the surcharge being edited, replaced in place.
   - The preview row shows:
     - the dynamic tariff in EUR/kWh as its state;
     - `day_ahead_price` and `surcharges` as attributes.
3. **Errors and gaps:**
   - Invalid input produces the T-01 validation error instead of a preview.
   - Without a current cached interval, the preview reports that no current
     price is known.
4. **If it does not render:** the add and edit forms show a worked example
   in their description instead. The example is based on the current interval
   and the saved surcharges. The report records the deviation under US-04 AC4.
5. Every new string is in English and German.

## TDD behaviors and concrete evidence

Seam S4 (or S3 for the fallback description).

- Subscribe with valid add input, valid edit input, invalid input, and no
  current interval, and assert the event values against the T-01 worked
  example.
- Demo screenshot of the rendered preview, or of the fallback.

Run `python -m pytest -q tests/test_config_flow.py` plus Ruff, then the full
suite.

**Expected files:** `config_flow.py`, the translations and
`tests/test_config_flow.py`.
