# T-05 - Manage surcharges in the options menu

Status: resolved
Epic: `dynamic-tariff`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-01.
**Prerequisites:** T-01, T-02.
**Outcome:** Operators add, edit, remove and reorder surcharges through a
guided options menu. The auction option keeps working as before.
**Kind:** code.

## Acceptance criteria

1. *Configure* shows a menu with five entries:
   - **Auction**
   - **Add surcharge**
   - **Edit surcharge**
   - **Remove surcharge**
   - **Reorder surcharges**

   The edit, remove and reorder entries are hidden when no surcharges exist,
   and **Add surcharge** aborts with an explanation when 20 surcharges exist.
2. **Add surcharge** asks for the kind, then shows that kind's form. Each value
   field uses a box number input that accepts decimals such as 2.05, and
   shows its unit in the form:

   | Kind | Fields |
   |---|---|
   | Fixed amount | name, value in ct/kWh |
   | Percentage of the day-ahead price | name, value in %, absolute-value option |
   | Percentage of the subtotal | name, value in % |

   The surcharge is appended to the end of the list.
3. **Edit surcharge** asks the operator to pick a surcharge, then shows its
   kind's form filled with the current values. The kind can't be changed.
4. **Remove surcharge** asks the operator to pick one or more surcharges,
   then asks for confirmation.
5. **Reorder surcharges** asks the operator to pick a surcharge and a new
   position, from 1 to the number of surcharges.
6. Validation shows a specific error on the affected field for each case:
   - empty name;
   - duplicate name;
   - out-of-range percentage;
   - non-finite value.

   The validation rules come from T-01.
7. Completing a surcharge action stores the options in T-01's format, keeps
   the stored auction and reloads the entry. ENTSO-E is not contacted.
8. **Auction** keeps today's form and ENTSO-E check, and keeps the stored
   surcharges.
9. Every new string is in English and German.

## TDD behaviors and concrete evidence

Seam S3, with the ENTSO-E client patched as in `tests/test_config_flow.py`.

- Each menu path end to end, with the stored options asserted.
- Each validation error.
- Menu entries without surcharges and with 20 surcharges.
- No client call for surcharge actions; a client call for an auction change.
- Surcharges preserved across an auction change, and the auction preserved
  across surcharge actions.

Run `python -m pytest -q tests/test_config_flow.py tests/test_translations.py`
plus Ruff, then the full suite.

**Expected files:** `config_flow.py`, `const.py`, the translations and
`tests/test_config_flow.py`.
