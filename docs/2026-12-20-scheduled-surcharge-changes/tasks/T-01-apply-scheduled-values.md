# T-01: Apply scheduled values per price interval

Status: resolved

- **ID:** T-01
- **Stories:** [US-01](../user-stories.md#us-01-the-tariff-switches-on-the-effective-date),
  [US-04](../user-stories.md#us-04-existing-setups-keep-working) criteria 1 and 3
- **Prerequisites:** none

## Outcome

A surcharge can carry scheduled values in its stored options. Every reported
price uses, for each price interval, the values in effect at that interval's
start. This covers the price breakdown, the current and next price, the daily
statistics, the price horizon schedule, the price-schedule service, the chart
card data and the options-flow preview. The options flow is not changed in
this task; scheduled values are set through stored options.

## Acceptance criteria

1. A surcharge's stored option accepts an optional `schedule` list. Each item
   has `effective_date` (ISO date, `YYYY-MM-DD`) and `value`, stored like the
   base `value`: an exact decimal string in EUR/kWh or as a fraction. A
   surcharge without `schedule` and one with an empty `schedule` behave the
   same.
2. Writing surcharges back to options keeps the base `value` where it is today
   and writes `schedule` sorted by effective date.
3. Reading the options rejects, with a `SurchargeError` that carries the
   surcharge's index and a distinct problem:
   - two scheduled values with the same effective date;
   - more than 10 scheduled values;
   - an invalid date or value;
   - a percentage outside -100 % to 1000 %.
4. The value in effect at an instant is the latest scheduled value whose
   effective date at 00:00 Europe/Berlin (the bidding zone's market time zone)
   is at or before the instant. Before the first effective date, it is the base
   value.
5. Every caller of the price breakdown passes the interval's start. With a
   scheduled value effective tomorrow, today's intervals use the base value and
   tomorrow's the scheduled value. This holds in every reported price listed in
   the outcome, including on a daylight-saving transition day.
6. Options stored before this epic give the same reported prices as before.
7. Storing options that differ from the loaded ones only in scheduled values
   reloads the entry, so the change takes effect without a restart.

## Verification

Agreed seams: the **tariff calculation** and the **entities and service**.

- Tariff tests (`tests/test_tariff.py`):
  - the effective value before, at and after each effective date;
  - the 00:00 Europe/Berlin boundary on a normal day and on a daylight-saving
    day;
  - several scheduled values, and a scheduled value of 0;
  - the options round trip and sorting;
  - each rejection in criterion 3.
- Entity and service tests (`tests/test_sensor.py`, `tests/test_services.py`),
  with a frozen clock and cached prices spanning an effective date:
  - the current and next price;
  - the daily statistics;
  - the `prices` attribute of the price horizon;
  - the service response.
  Expected values are worked by hand from fixture prices.
- A lifecycle test (`tests/test_lifecycle.py`): updating the stored options
  with only a new scheduled value reloads the entry, and the entities report
  it.
- The existing suite stays green unchanged, which covers criterion 6.

## Definition of done

The shared definition of done in [tasks.md](../tasks.md), plus the report
`reports/T-01-apply-scheduled-values.md`.
