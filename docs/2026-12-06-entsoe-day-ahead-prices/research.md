# ENTSO-E day-ahead price research

Access date: **2026-12-06**.
Scope: data acquisition, interpretation and implementation recommendations.
No authenticated ENTSO-E requests were made; no token was available.

This report compiles the background research already collected in this session.
Its original shell-save request became stuck awaiting an invisible permission
prompt. The operator authorized recovery through the normal file-edit tool.
Recovered recommendations have been reconciled with the selected MVP; errors
and unsupported assumptions in the draft are not treated as API facts.

Labels used below:

- **Verified:** supported by the identified owning documentation or source.
- **Derived:** arithmetic or interpretation based on verified facts.
- **Proposed:** a project choice, not an upstream guarantee.
- **Unverified:** missing evidence, indirect evidence or limited access.

## Summary

- Use the HTTPS ENTSO-E machine-to-machine API, not scraping the transparency
  website: `https://web-api.tp.entsoe.eu/api`.
- Each operator obtains a personal API token. Query day-ahead price documents
  with `documentType=A44`, matching bidding-zone `in_Domain`/`out_Domain` and
  `contract_MarketAgreement.type=A01`.
- Germany/Luxembourg is `10Y1001A1001A82H`, not a German control-area or
  historical Germany/Austria/Luxembourg code.
- XML contains UTC periods, native resolutions, signed decimal prices and
  currency/unit metadata. A03 is a change-point curve, not necessarily a list
  with every interval explicitly present.
- HTTP success does not guarantee a price document. Parse acknowledgment
  reasons; **code 999 alone must not be interpreted as no-data**.
- A small direct asynchronous client is preferable for this narrow integration
  to a synchronous pandas-oriented runtime dependency.
- Do not guarantee an ENTSO-E publication hour, assume 24-hour days, average
  conflicting auction series, hardcode current price limits or assert blanket
  redistribution permission.

## Sources and evidence quality

All links were investigated by the researcher on the access date above.
First-party sources are preferred. Source-code observations about entsoe-py
describe that library, not normative ENTSO-E behavior.

| ID | Owning source | Evidence limitations |
| --- | --- | --- |
| S1 | [ENTSO-E Postman collection, Energy Prices](https://documenter.getpostman.com/view/7009892/2s93JtP3F6#3b383df0-ada2-49fe-9a50-98b1bb201c6b) | JS-rendered HTML; researcher read the underlying public collection JSON and its published example, not a live price response. |
| S2 | [TP help: obtaining a security token](https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188) | First-party help text. |
| S3 | [Request endpoint](https://transparencyplatform.zendesk.com/hc/en-us/articles/15696677194644) | First-party help text. |
| S4 | [Request methods](https://transparencyplatform.zendesk.com/hc/en-us/articles/15696643163924) | GET documented; POST screenshot details were not fully verified. |
| S5 | [Request time intervals](https://transparencyplatform.zendesk.com/hc/en-us/articles/12783280128404) | First-party help text. |
| S6 | [Response time zone](https://transparencyplatform.zendesk.com/hc/en-us/articles/12786431986964) | First-party examples and market-time-zone cautions. |
| S7 | [Response time period](https://transparencyplatform.zendesk.com/hc/en-us/articles/12786736668180) | First-party time-window guidance. |
| S8 | [Rejection of request](https://transparencyplatform.zendesk.com/hc/en-us/articles/15854332833300) | Documents acknowledgments; not a complete HTTP status/authentication specification. |
| S9 | [API query size limits](https://transparencyplatform.zendesk.com/hc/en-us/articles/15854536354964) | First-party limits. |
| S10 | [API rate limit, part 1](https://transparencyplatform.zendesk.com/hc/en-us/articles/12783148966036) and [part 2](https://transparencyplatform.zendesk.com/hc/en-us/articles/12783223209876) | First-party quota/backoff guidance; no verified Retry-After contract. |
| S11 | [A01 versus A03](https://transparencyplatform.zendesk.com/hc/en-us/articles/30262342482961) and [ENTSO-E curve specification v1.4](https://eepublicdownloads.entsoe.eu/clean-documents/EDI/Library/cim_based/Introduction_of_different_Timeseries_possibilities__curvetypes__with_ENTSO-E_electronic_document_v1.4.pdf) | Curve/position semantics from the owning EDI specification. |
| S12 | [Area list with EIC identifiers](https://transparencyplatform.zendesk.com/hc/en-us/articles/15885757676308) | First-party area types and identifiers. |
| S13 | [Energy Prices, Article 12.1.D](https://transparencyplatform.zendesk.com/hc/en-us/articles/16647234190100) | First-party publication ownership/update information. |
| S14 | [Regulation 543/2013, Article 12](https://www.legislation.gov.uk/eur/2013/543/article/12) | Official UK mirror used after EUR-Lex retrieval returned no usable text. |
| S15 | [TP legal terms and conditions](https://transparencyplatform.zendesk.com/hc/en-us/articles/40921911218961-Legal-Terms-and-Conditions) | Terms PDF attachment 40921869376401 was text-extracted; not legal advice. |
| S16 | Free-reuse list attached to [TP legal terms](https://transparencyplatform.zendesk.com/hc/en-us/articles/40921911218961-Legal-Terms-and-Conditions) | Attachment 40921869379729, dated 2023-10-18; full text re-extracted and checked 2026-12-12. |
| S17 | [NEMO Committee SDAC 15-minute go-live release](https://www.nemo-committee.eu/assets/files/market-coupling-steering-committee-confirms-go-live-of-15-minute-mtu-in-sdac-on-trading-day-30-september-2025-for-delivery-day-1-october-2025.pdf) | Search snippet from an owning publication only; full PDF not verified. |
| S18 | [ACER HMMCP decision, Annex I](https://www.acer.europa.eu/sites/default/files/documents/Individual%20Decisions_annex/ACER%20Decision%2001-2023%20on%20HMMCP%20SDAC%20-%20Annex%201.pdf) | Snippet only; current active price limits not verified. |
| S19 | [SDAC fallback manual](https://www.omip.pt/sites/default/files/2025-11/sdac-fallback-manual.pdf) | Owning market participant hosts it; snippet only. |
| S20 | [entsoe-py source](https://github.com/EnergieID/entsoe-py) and [PyPI metadata](https://pypi.org/pypi/entsoe-py/json) | Community client, not an ENTSO-E product. Inspected default-branch source; no pinned reference commit recorded. |

The research also encountered secondary reporting about the 2018 DE-LU/AT
split. It is not needed to establish the selected current zone and is not used
here as authoritative historical evidence.

## 1. Access and request construction

### Token onboarding

**Verified, S2:** register and verify an account on the transparency platform;
email `transparency@entsoe.eu` with subject `RESTful API access` and the
registered email address. After confirmation, sign in to My Account and
generate a token. The help page describes access being granted within three
working days; the project must not guarantee the operator's actual approval
time.

**Verified, S3/S4:** production uses
`https://web-api.tp.entsoe.eu/api`; the test endpoint is
`https://web-api.tp-iop.entsoe.eu/api`. HTTPS is required. The GET examples
provide the token as `securityToken` in the query.

**Unverified:** no header-authentication alternative was established.
Token-bearing URLs can appear in HTTP exception strings, so the client must
not expose raw request exceptions/URLs in logs or UI errors.

### Price parameters

**Verified, S1/S5:**

| Parameter | Meaning |
| --- | --- |
| `documentType=A44` | Price document. |
| `in_Domain`, `out_Domain` | Matching bidding-zone EIC identifiers. |
| `periodStart`, `periodEnd` | UTC timestamps formatted `yyyyMMddHHmm`. |
| `contract_MarketAgreement.type=A01` | Select day-ahead rather than intraday (`A07`). |
| `curveType` | A01 sequential fixed blocks or A03 variable-sized blocks; collection documents A03 as default. |
| `classificationSequence_AttributeInstanceComponent.position` | Optional integer auction/classification selector; its market-specific meaning is not sufficiently verified. |
| `offset` | Pagination offset; collection describes pages of up to 100 TimeSeries. |

**Verified, S1/S9:** day-ahead requests can cover up to one year, and a response
can contain up to 100 TimeSeries. A two-delivery-day MVP avoids historical
backfill, but its parser must not silently accept an apparently truncated or
ambiguous result.

Illustrative DE-LU request for the Berlin delivery day 2026-12-07:
local 00:00 to the next local 00:00 corresponds to
2026-12-06T23:00Z through 2026-12-07T23:00Z.

```text
GET https://web-api.tp.entsoe.eu/api
  ?securityToken=YOUR_SECURITY_TOKEN
  &documentType=A44
  &in_Domain=10Y1001A1001A82H
  &out_Domain=10Y1001A1001A82H
  &periodStart=202612062300
  &periodEnd=202612072300
  &contract_MarketAgreement.type=A01
```

This is a derived example, not an executed request. The HTTP library should
encode parameter values; operators should not put real tokens into committed
examples, shared logs or screenshots.

### Multiple-auction selection remains an evidence gap

**Verified about S20, not an API guarantee:** entsoe-py's DE-LU and AT price
requests select classification position 1, describing it as SDAC. The
published AT sample in S1 instead contains position 2. The recovered first-party
material did not establish a general rule resolving that difference.

**Proposed:** always request the documented day-ahead contract. Accept only
series matching the requested market and supported metadata; deduplicate
identical coverage. Do not average competing auction prices, choose whichever
series appears first, or infer that highest classification position means the
latest revision. Conflicting candidates produce an explicit ambiguous-data
failure until an authoritative selector is established.

Whether to add a fixed position-1 filter must be decided with adequate evidence,
not copied from a community client as a universal fact.

## 2. XML and interval interpretation

**Verified, S1:** the published sample uses
`Publication_MarketDocument`, namespace
`urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:3`.
Document fields include identifier, revision, document type and creation time.
Per-series fields include domain identifiers, contract/auction information,
currency, price unit, curve type and periods.

Relevant shape, deliberately schematic:

```text
Publication_MarketDocument
  type = A44
  TimeSeries
    in_Domain.mRID / out_Domain.mRID
    contract_MarketAgreement.type
    currency_Unit.name
    price_Measure_Unit.name
    classificationSequence_AttributeInstanceComponent.position
    curveType
    Period
      timeInterval.start / end
      resolution
      Point
        position
        price.amount
```

**Verified, S1/S11:** positions are one-based; their UTC start is period start
plus `(position - 1) * resolution`. The published sample uses `PT15M`,
`EUR`, `MWH` and signed decimal amounts, including negative values.

**Derived:** currency/MWh divided by 1,000 is currency/kWh. Keep sign and
precision; do not clamp negatives or round before aggregation. Other source
currencies must be read from metadata; this research did not verify a complete
list of markets/currencies.

### A01 and A03 must not use the same missing-point rule

**Verified, S11:**

- A01 provides a point for each position. A missing point must not be
  forward-filled as though it were explicitly priced.
- A03 provides change positions. A block extends to the next change position;
  the last block extends to the period end. Missing intermediate positions
  inside an established block are not publication gaps.

**Proposed:** retain the period's native resolution when expanding valid A03
blocks into interval records. Do not call this speculative gap-filling:
it is decoding the documented curve. Require a valid initial block and
in-range ordered positions; never extend a block across another period or
past its documented end.

Parse every relevant period; preserve metadata needed to detect inconsistent
currency/unit/contract information and conflicting overlaps. Sort UTC instants
and assess full local-day coverage only after decoding and selecting data.

## 3. UTC, market days and DST

**Verified, S5/S6/S7:** request and response timestamps are UTC. Daily response
windows account for the area's configured market time zone, which can differ
from geography because of market arrangements. First-party examples show
different UTC midnight offsets in winter and summer.

**Proposed for the selected zone:** Berlin delivery days, consistent with the
user's confirmed scope and the DE-LU zone mapping in S20. Use IANA
`Europe/Berlin`, not a fixed CET offset and not the Home Assistant host's
configured time zone. Validate the returned coverage against the requested
market-day window rather than silently shifting source timestamps.

**Derived:** spring-forward and fall-back Berlin days have 23 and 25 elapsed
hours. At 15-minute resolution, complete coverage has 92 and 100 intervals,
rather than always 96. Repeated local-clock times are different UTC instants.
Compute each local midnight separately before converting to UTC.

**Proposed:** store and compare aware UTC instants, use half-open intervals,
and derive daily statistics using elapsed duration. Keep local delivery-date
metadata for schedule responses, cache rotation and operator documentation.

## 4. Resolution, publication and price limits

**Indirect evidence, S17:** the owning SDAC announcement snippet gives
2025-09-30 trading / 2025-10-01 delivery for the 15-minute transition. S20
contains the same go-live date and its own resampling behavior.
The full announcement was not verified; do not use it to override XML.

**Verified, S1:** a published AT example already contains PT15M periods.
It does not establish today's per-zone behavior or why that sample predates
the announced transition.

**Proposed:** decode supported PT15M/PT30M/PT60M native resolutions without
hourly resampling. Actual PT30M publication in DE-LU was not established;
support is a bounded parser capability, not a claim about that market's current
schedule. Reject unknown resolutions explicitly.

**Verified, S13/S14:** Article 12.1.D concerns day-ahead prices per market time
unit and bidding zone. Publication is described as no later than one hour
after gate closure; TP guidance refers to matching-algorithm output timing.
Prices are supplied by power exchanges/TSOs and can be updated.

**Unverified:** no guaranteed ENTSO-E API availability hour was established.
SDAC auction/result clock times from snippets do not establish an API deadline.
The recovered draft's suggestion that tomorrow data cannot appear before about
13:00 is not treated as fact.

**Proposed:** treat valid missing/partial tomorrow publication as normal,
poll conservatively without assuming a fixed publication instant, and periodically
refetch complete data for corrections. Keep API polling separate from local
price-boundary updates.

**Verified, S1:** negative prices are present. S18 describes adjustable
harmonized limits, but current active bounds were not verified.
Do not hardcode historical bounds or add unnecessary configurable sanity limits.

## 5. Acknowledgments, errors and backoff

**Verified, S8:** invalid/missing parameters, oversized queries and no matching
data can yield `Acknowledgement_MarketDocument`. The shown no-data example
contains reason code `999` and text `No matching data found`.

**Important correction:** generic rejection code 999 does not independently
prove that tomorrow is simply unpublished. Inspect the documented reason text
and relevant structure. Only explicit no-matching-data evidence yields a normal
no-data result; other or unknown rejections are errors.

**Verified about S20:** entsoe-py checks acknowledgment text, including for
HTTP 200 responses. Its behavior supports the need to inspect the XML root,
but is not a complete ENTSO-E HTTP contract.

**Unverified:** exact current invalid-token status/body behavior and no-data
HTTP status were not confirmed live. Implementation must distinguish explicit
authentication evidence from generic malformed-query/no-data errors, without
classifying every rejection as invalid authentication.

**Verified, S10:** documented quota is 400 requests/minute per token;
overuse can cause a temporary ban, with unban described as roughly ten minutes.
The guidance mentions HTTP 429, recommends client-side throttling and gives
a five-minute upstream timeout.

**Unverified:** no first-party Retry-After header guarantee was established.
If received, it should still be respected after safe validation.

**Proposed implementation policy for ticket approval:**

- One shared in-flight refresh per entry; two small local-day queries or one
  combined window may be used, but retain per-day coverage/publication status.
- Normal refresh every 60 minutes; while tomorrow is absent/partial, refresh
  every 15 minutes, without relying on a publication-hour assumption.
- Bounded per-request timeout, proposed 30 seconds.
- HTTP 429: honor valid Retry-After and use at least ten minutes of backoff;
  otherwise use the documented ban guidance rather than immediate retries.
- Transient network/server failures: bounded exponential backoff and jitter,
  no retry loop inside each sensor or schedule action.
- Authentication failure: stop unauthorized retries and request reauthentication.
- Report failure health explicitly; retain only independently validated,
  time-relevant cached coverage. Restore health after genuine successful
  retrieval, not after returning cached data.

These numbers are project proposals, not upstream mandated polling constants.
Concrete test clocks and request-count assertions belong in ticket planning.

## 6. Bidding-zone identifiers

**Verified, S12:**

| Area | EIC | Listed area type relevant to price queries |
| --- | --- | --- |
| Germany/Luxembourg | `10Y1001A1001A82H` | BZN: DE-LU. Selected MVP. |
| Austria | `10YAT-APG------L` | BZN: AT. Outside MVP. |
| Germany/Austria/Luxembourg | `10Y1001A1001A63L` | Listed DE-AT-LU BZN; historical context, not selected. |
| Germany | `10Y1001A1001A83F` | IPA entry; do not substitute for selected DE-LU BZN. |
| Luxembourg | `10YLU-CEGEDEL-NQ` | CTA entry; do not substitute for selected DE-LU BZN. |

Do not infer present price availability for every listed area type or add
free-form EIC configuration merely because the API accepts strings.
The user's MVP selects only the verified DE-LU market.

## 7. Runtime dependency choice

**Verified about S20:** entsoe-py is a third-party MIT-licensed community
library. The inspected package metadata requires Python >=3.12 and depends on
`requests`, `pytz`, `pandas>=2.2.0` and `beautifulsoup4>=4.11.1`.
Its HTTP and retry-sleep paths are synchronous. It contains pagination,
curve interpretation, market-specific selection, token masking and
resampling behavior that must not silently become this project's semantics.

**Proposed:** use a direct asynchronous client with Home Assistant's shared
aiohttp session and a small typed price model. This preserves the template's
async pattern and avoids a synchronous pandas-oriented dependency for a
single-document, two-day query.

Trade-off: the project owns a narrowly scoped, well-tested XML/error surface
and must track upstream changes. entsoe-py is useful prior art, not a normative
test oracle; expected fixture values should come from the documented protocol
and independently worked examples.

Choose an XML parser against the pinned runtime, bound response size and reject
malformed documents. Do not add a library speculatively. The researcher did
not verify parser/helper availability in Home Assistant; see the separately
verified [repository assessment](repository-assessment.md) for Home Assistant
session, runtime and compatibility facts.

## 8. Attribution and data reuse

**Verified from text-extracted S15:** terms require good-faith use, attribution
to the ENTSO-E Transparency Platform, no implied endorsement, and respect for
the primary owner's rights. They direct automated users to the machine-to-machine
interface rather than GUI robot access. ENTSO-E does not guarantee the data's
accuracy.

**Verified from S16 (list of 18 October 2023, re-checked 2026-12-12):** listed
data may be freely copied, redistributed and adapted under CC-BY 4.0 with
attribution and indication of changes. The list's Transparency Regulation
Article 12.1 entries are 12.1.a, 12.1.b, 12.1.c and 12.1.g only; **Article
12.1.D day-ahead prices are not on the list**. They are therefore not
CC-BY-licensed, and Terms of Use §3.1 requires the Primary Owner of Data's
prior agreement for any use that risks prejudicing its copyright or related
rights.

**Proposed safeguards:**

- Each user's installation fetches directly with that user's token; no shared
  project token, hosted relay or project-operated data redistribution service.
- Use synthetic protocol fixtures; do not commit downloaded real schedules.
- Attribute ENTSO-E Transparency Platform as source, and distinguish the
  currency/MWh to currency/kWh transformation.
- Original Grid Price branding must not imply ENTSO-E sponsorship.
- Do not assert that local storage/public resale/republication is universally
  licensed. Document operator responsibility; seek primary-owner clarification
  before any redistribution use.

The local persisted cache requested by the user is not a project-hosted relay.
Its inclusion is a product decision, not a legal conclusion that every use is
permitted. No legal advice or definitive rights clearance is claimed here.

## 9. Selected MVP and unresolved evidence

The [story draft](user-stories.md) governs scope:
DE-LU, native intervals in source-currency/kWh, scalar price/statistics sensors,
a cached response action, tomorrow availability, separate refresh health,
bounded persistence, and HACS-ready/manual packaging.

Recommendations in the original background draft for Austria, arbitrary EIC
entry, hourly resampling, price-list attributes, optional cent/MWh variants
and historical backfill were not selected and are not added scope.

Remaining evidence gaps:

1. Authoritative DE-LU classification/auction selection when several conflicting
   day-ahead TimeSeries exist. Proposed safe behavior is explicit ambiguity
   failure, not an unverified position-1 filter.
2. Live invalid-token/no-data statuses and headers. Verify with authorized
   operator access; automated tests use documented/synthetic responses and
   preserve unknown-response errors.
3. Full visual verification of the free-reuse PDF and primary-owner rights
   for any publication beyond personal direct API consumption.
4. Full owning SDAC/ACER/fallback documents rather than snippets if those
   timelines/limits become acceptance requirements. They are not required to
   decode data-driven native intervals.

No live-access, legal-clearance, public-HACS-validation or runtime-test claim
is made by this documentation-only research.
