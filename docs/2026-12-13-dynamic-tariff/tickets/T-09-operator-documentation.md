# T-09 - Document surcharges and the dynamic tariff

Status: resolved
Epic: `dynamic-tariff`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-08.
**Prerequisites:** T-03, T-04, T-05, T-07, T-08, T-10.
**Outcome:** The README explains surcharges and the dynamic tariff, and
describes every changed entity, attribute and action accurately.
**Kind:** documentation.

## Acceptance criteria

1. A README section on surcharges explains:
   - the three kinds and the calculation order;
   - that values are entered net of VAT, with VAT added last as a percentage
     of the subtotal;
   - the absolute-value option;
   - behavior with negative day-ahead prices;
   - the options menu.
2. It includes a clearly labelled illustrative German example: network
   charges, Stromsteuer 2.05 ct/kWh and VAT 19 %, with the resulting worked
   price. It tells operators to take the values from their own bill.
3. Statements that the integration reports only wholesale prices or does not
   handle supplier tariffs are updated. The scope list still excludes standing
   charges and the tariff comparison.
4. The entity table, the `prices` attribute, the `get_prices` response and the
   new `get_chart_card` action match T-03, T-04 and T-08.
5. The Energy dashboard guidance says the current price sensor includes the
   surcharges.
6. The README links ADR 0007.
7. The README says that entity IDs follow the system language when the
   entities are first created, shows the English entity IDs and links
   ADR 0008.

## Verification

- Review the README against these criteria and against the behavior of the
  integrated code. Recompute the worked example by hand.
- Run `python -m pytest -q tests/test_example_card.py`.
- Run the full suite once.

**Expected files:** `README.md`.
