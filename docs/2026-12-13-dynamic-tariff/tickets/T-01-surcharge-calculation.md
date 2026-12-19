# T-01 - Calculate the dynamic tariff from ordered surcharges

Status: resolved
Epic: `dynamic-tariff`; plan, dependency graph and integration record in [tickets.md](../tickets.md).

**Stories:** US-02 (calculation), US-01 AC6 (validation rules), shared
acceptance requirements.
**Prerequisites:** none.
**Outcome:** A Home Assistant-independent module turns the stored surcharge
options into validated surcharges and computes each interval's price
breakdown exactly.
**Kind:** code.

## Acceptance criteria

1. A surcharge has a name, one of three kinds (fixed amount, percentage of
   the day-ahead price, percentage of the subtotal), a value and, for
   percentage of the day-ahead price only, the absolute-value option.
2. The stored options format is defined here: a JSON-serializable list in
   configured order.
   - Fixed amounts are stored in EUR/kWh and percentages as fractions.
   - Values are stored so that they convert to `Decimal` exactly; ct/kWh and %
     inputs are converted once, when stored.
   - A missing list means no surcharges.
3. Building surcharges from the stored options rejects each of these with a
   distinguishable reason:
   - an empty name;
   - a name that duplicates another case-insensitively;
   - a non-finite value;
   - a percentage outside −100 % to +1000 %;
   - more than 20 surcharges.
4. The price breakdown of a day-ahead price contains:
   - the day-ahead price;
   - each surcharge's amount, in order;
   - the dynamic tariff.

   It is calculated as in the shared requirements of the stories, with
   `Decimal` arithmetic and no rounding.
5. With no surcharges, the dynamic tariff equals the day-ahead price and the
   amounts are empty.

## TDD behaviors and concrete evidence

Seam S1. Use hand-written worked examples, in EUR/kWh.

- **Fixed amounts and VAT:** day-ahead 0.0841, +12 ct, +2.05 ct, VAT 19 %
  gives amounts 0.12, 0.0205 and 0.042674, and a tariff of 0.267274
  exactly.
- **Ordering:** a percentage of the subtotal placed before versus after a
  fixed amount gives different results.
- **Sign:** with a negative day-ahead price, a 3 % percentage of the
  day-ahead price keeps the sign without the option and is positive with it.
- **Negative subtotal:** VAT gives a negative amount, and the amounts still
  sum exactly to the tariff.
- **Validation:** each rule in AC3, and stored → loaded round-trips exactly.

Run `python -m pytest -q tests/test_tariff.py` plus Ruff.

**Expected files:** a new calculation module (for example `tariff.py`) and
`tests/test_tariff.py`.
