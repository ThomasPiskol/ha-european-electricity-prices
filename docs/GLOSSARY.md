# Grid Price

Language for a read-only integration that exposes wholesale electricity prices
for a selected market.

## Language

**Bidding zone**:
A market area with a common day-ahead electricity price. Germany/Luxembourg is
one bidding zone, not a choice between two country prices.
_Avoid_: Country price, grid region

**Day-ahead price**:
The wholesale market price for electricity delivered during a specified interval
on the next delivery day. It is not the customer's final electricity tariff.
_Avoid_: Household tariff, total energy cost

**Delivery day**:
The calendar day in the bidding zone's market time zone during which the
electricity is delivered. Its elapsed duration can change at daylight-saving
transitions.
_Avoid_: UTC day, fixed 24-hour day

**Day-ahead auction**:
The auction whose results define a day-ahead price. For a bidding zone there may
be several: SDAC, the coupled European auction with gate closure at 12:00, and
EXAA, a separate auction at 10:15. Their prices differ and are never mixed in
one price schedule.
_Avoid_: Sequence, classification position, market

**Price interval**:
A half-open delivery interval, including its start and excluding its end, with
one price and its currency/unit. The interval need not last one hour.
_Avoid_: Hourly price, slot number

**Price schedule**:
An ordered collection of price intervals for a delivery day. A complete schedule
covers that entire day without gaps or conflicting overlaps.
_Avoid_: Price array, 24 prices, price forecast

**Price horizon**:
The end of the uninterrupted run of price intervals that starts with the current
price's interval. A later interval after a gap does not extend it. There is no
price horizon when no interval contains the present instant.
_Avoid_: Last price, known-until time, forecast horizon

**Current price**:
The price of the interval containing the present instant. A previously fetched
price is not current after that interval ends.
_Avoid_: Latest fetched price

**Next price**:
The price of the interval starting immediately after the current interval,
including across delivery-day boundaries when that interval is known.
_Avoid_: Next hour price

**Daily average price**:
The price averaged across a complete delivery day, weighted by each interval's
elapsed duration.
_Avoid_: Simple point average

**Tomorrow-data availability**:
Whether a complete price schedule is known for the next delivery day. Missing
or partial publication is not a zero-price schedule.
_Avoid_: API availability

**Expected publication time**:
The local time, on the day before delivery, after which a day-ahead auction's
prices are normally available: one hour after its gate closure. It guides when
to look, never whether prices are valid; actual publication can be later.
_Avoid_: Publication deadline, release hour

**Security token**:
The operator's personal ENTSO-E credential that authorizes price requests. Each
operator uses their own; it is never shared, published or redistributed.
_Avoid_: API key, project token

**Refresh health**:
Whether the latest refresh, covering every requested delivery day, succeeded.
It is distinct from whether previously retrieved intervals still cover the
present time.
_Avoid_: Price validity
