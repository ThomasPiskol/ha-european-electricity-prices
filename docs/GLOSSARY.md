# German Electricity Prices

Language for an integration that exposes wholesale electricity prices for the
Germany/Luxembourg bidding zone from several data sources and compares what
metered consumption costs under a dynamic tariff with a fixed tariff.

## Language

**Bidding zone**:
A market area with a common day-ahead electricity price. Germany/Luxembourg is
one bidding zone, not a choice between two country prices.
_Avoid_: Country price, grid region

**Day-ahead price**:
The wholesale market price for electricity delivered during a specified interval
on the next delivery day. It is not the customer's final electricity tariff.
_Avoid_: Household tariff, total energy cost, grid price

**Surcharge**:
A named charge added to the day-ahead price to form the price a customer pays
per kWh, such as a supplier markup, network charges, levies or VAT. Surcharges
apply in their configured order, each to the running subtotal, and their values
exclude VAT. A surcharge keeps its name, kind and position over time; only its
value can change, through scheduled values.
_Avoid_: Grid price, fee (unqualified), price line, component, formula

**Base value**:
The value a surcharge has before the effective date of its first scheduled
value, and always when it has none.
_Avoid_: Default value, initial value, current value

**Scheduled value**:
A value a surcharge takes for every price interval from its effective date
onwards, until the next scheduled value of that surcharge. Before its first
effective date a surcharge uses its base value. A surcharge introduced or
abolished on a date has a value of 0 before or after it.
_Avoid_: Version, rate period, future price

**Effective date**:
The delivery day from whose start a scheduled value applies. Each scheduled
value of one surcharge has a different effective date.
_Avoid_: Valid-from timestamp, change time

**Surcharge amount**:
What one surcharge adds to the subtotal for one price interval. It is signed:
a percentage applied to a negative subtotal yields a negative amount.
_Avoid_: Segment, delta

**Price breakdown**:
A dynamic tariff for one price interval split into its day-ahead price and the
surcharge amount of each surcharge, which sum exactly to the dynamic tariff.
_Avoid_: Components, decomposition

**Dynamic tariff**:
The per-kWh price a customer pays for a price interval: that interval's
day-ahead price plus surcharges.
_Avoid_: Day-ahead price, spot price (when surcharges are included)

**Fixed tariff**:
A per-kWh price that does not vary by price interval, including all
surcharges, used as the baseline for comparison.
_Avoid_: Flat price, reference price

**Delivery day**:
The calendar day in the bidding zone's market time zone during which the
electricity is delivered. Its elapsed duration can change at daylight-saving
transitions.
_Avoid_: UTC day, fixed 24-hour day

**Day-ahead auction**:
The auction whose results define a day-ahead price. The integration uses only
SDAC, the coupled European auction with gate closure at 12:00. EXAA, a separate
auction at 10:15 with different prices, is not used and never mixed in. See
[ADR-0010](adr/0010-sdac-only.md).
_Avoid_: Sequence, classification position, market

**Price interval**:
A half-open delivery interval, including its start and excluding its end, with
one price and its currency/unit. The interval need not last one hour.
_Avoid_: Hourly price, slot number

**Price schedule**:
An ordered collection of price intervals for a delivery day. A complete schedule
covers that entire day without gaps or conflicting overlaps.
_Avoid_: Price array, 24 prices, price forecast

**Combined price schedule**:
The price schedule formed by taking, for each instant, the price of the
highest-priority data source that has a price interval containing that instant.
Its intervals can come from different data sources, even within one delivery
day.
_Avoid_: Merged prices, fallback price, best price

**Price horizon**:
The end of the uninterrupted run of price intervals that starts with the current
price's interval. A later interval after a gap does not extend it. There is no
price horizon when no interval contains the present instant.
_Avoid_: Last price, known-until time, forecast horizon

**Current price**:
The dynamic tariff of the interval containing the present instant. A previously
fetched price is not current after that interval ends.
_Avoid_: Latest fetched price

**Next price**:
The dynamic tariff of the interval starting immediately after the current
interval, including across delivery-day boundaries when that interval is known.
_Avoid_: Next hour price

**Daily average price**:
The dynamic tariff averaged across a complete delivery day, weighted by each
interval's elapsed duration.
_Avoid_: Simple point average

**Tomorrow-data availability**:
Whether a complete price schedule is known for the next delivery day. Missing
or partial publication is not a zero-price schedule.
_Avoid_: API availability

**Expected publication time**:
The local time, on the day before delivery, after which the SDAC day-ahead
prices are normally available: one hour after its gate closure. It guides when
to look, never whether prices are valid; actual publication can be later.
_Avoid_: Publication deadline, release hour

**Data source**:
A publisher from which the integration retrieves the day-ahead prices of one
bidding zone: ENTSO-E, SMARD or Energy-Charts. For DE-LU all three publish the
same SDAC result; they differ in availability and timing, not in price. Each
has its own cache, retry state and refresh health.
_Avoid_: Provider, API, feed

**Data source entities**:
The entities of one selected data source: its current price, price horizon,
refresh status and last successful refresh. They show only that source's
prices and refresh health and are named with the source, for example "SMARD
current price".
_Avoid_: Provider sensors

**Combined entities**:
The entities that use the combined price schedule: current price, next price,
daily statistics, price horizon and tomorrow-data availability. The current and
next price, and each interval of the price horizon's schedule, name the data
source the price comes from. They have no refresh health of their own.
_Avoid_: Main entities, merged entities

**Source priority**:
The operator's ordering of the selected data sources, from most to least
preferred. At setup it is the selected sources in the order ENTSO-E, SMARD,
Energy-Charts. The options change the selection and reorder it; an added
source ranks last. A source is selected exactly when it is in the list.
_Avoid_: Fallback chain, source ranking

**Security token**:
The operator's personal ENTSO-E credential that authorizes price requests. Each
operator uses their own; it is never shared, published or redistributed.
_Avoid_: API key, project token

**Refresh health**:
Whether the latest refresh of one data source, covering every requested
delivery day, succeeded.
It is distinct from whether previously retrieved intervals still cover the
present time.
_Avoid_: Price validity
