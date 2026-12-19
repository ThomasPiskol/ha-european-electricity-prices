# T-11 report: Document and live-check data sources

## Changes

- **README** (US-10, reviewed against US-01 to US-10): the intro, the data
  source banner, Requirements (token only for ENTSO-E, three hosts), a new
  **Data sources and source priority** section (publishers, credentials,
  resolution, default priority, per-instant combination, example), Setup (stale
  "until the per-source entities arrive" sentence removed), `get_prices`
  (`no_data` no longer ENTSO-E-specific), How prices are interpreted, Refresh
  (per-source schedule, 429 for ENTSO-E and Energy-Charts, unpublished days are
  not failures, `.entsoe`/`.smard`/`.energy_charts` storage files),
  Troubleshooting and the License pointer. The old last section became **Data
  sources and licensing**, with a table that links each source's terms.
  - ENTSO-E: Terms of Use and the data item (links unchanged; Zendesk answers
    automated requests with HTTP 403, so they could not be fetched here).
  - SMARD: [Data use](https://www.smard.de/en/datennutzung) (and the German
    page), fetched and read: market data is CC BY 4.0, credited
    "Bundesnetzagentur | SMARD.de", and SMARD "is currently examining the
    licensing of wholesale prices" in the HEDWIG determination proceedings
    ([link](https://www.bundesnetzagentur.de/1067894), HTTP 200). The README
    says the licensing is **under review**.
  - Energy-Charts: the API documentation (`https://api.energy-charts.info/`,
    its `/price` description, fetched through `openapi.json`) states DE-LU is
    CC BY 4.0 from "Bundesnetzagentur | SMARD.de", published without changes.
    The README notes that SMARD's review may concern it too (my inference).
  - CC BY 4.0: https://creativecommons.org/licenses/by/4.0/ (HTTP 200).
- **ADR-0004** amended: each interval of the combined `prices` attribute and of
  the combined `get_prices` schedule carries `data_source`; a price horizon
  sensor exists once per source (same shape, no `data_source`); `get_prices`
  returns the combined schedule, `data_sources` health and an optional
  `data_source` field.
- **`scripts/live-check`** now checks SMARD and Energy-Charts (and ENTSO-E) for
  today and tomorrow through the integration's real clients and prints
  `status`, `intervals`, `nulls` (missing intervals; the clients cannot tell a
  `null` from an absent slot) and `resolution` per source and day. A day with
  no known interval prints `nulls=all resolution=n/a`. Energy-Charts requests
  are 31 s apart (limit 2 per minute) and a 429 prints `retry_after`. Errors
  print only the exception class. Without `ENTSOE_SECURITY_TOKEN` ENTSO-E is
  skipped with `awaiting_operator_verification` (exit code 0, was 2); with it,
  the previous raw shape and invalid-token checks run unchanged. Every line is
  scrubbed of the token before printing. Exit code is 1 if any check errored.
  The earlier "must not import the integration" choice is dropped, as the task
  asks for the real clients; the script adds the repository root to `sys.path`.
- **CONTRIBUTING** describes the new live check and the skipped ENTSO-E case.
- **SMARD client fix** (found by the live check, see below): a day beyond the
  newest week in SMARD's index is `NO_DATA`, not `PriceInvalidDataError`.

## Live check

Run on **2026-12-19 (Saturday), 14:25 UTC**, `python scripts/live-check`, token
set. The output was checked programmatically for the token value
(`grep -qF`): clean, and stderr was empty.

```text
live_check checked_at=2026-12-19T14:25:39Z zone=DE_LU days=2026-12-19,2026-12-20
smard day=2026-12-19 status=no_data intervals=0 nulls=all resolution=n/a
smard day=2026-12-20 status=complete intervals=96 nulls=0 resolution=15min
energy_charts day=2026-12-19 status=complete intervals=96 nulls=0 resolution=15min
energy_charts day=2026-12-20 status=complete intervals=96 nulls=0 resolution=15min
entsoe day=2026-12-19 status=no_data intervals=0 nulls=all resolution=n/a
entsoe day=2026-12-20 status=complete intervals=96 nulls=0 resolution=15min
valid_check http_status=200 schedule_status=ok curve_types=A03 resolutions=PT15M sequences=1 series_count=1 point_count=95
invalid_check http_status=401 schedule_status=no_data reason_codes=999
```

Without the token (`env -u ENTSOE_SECURITY_TOKEN`) the ENTSO-E lines are
replaced by `entsoe status=skipped reason=ENTSOE_SECURITY_TOKEN_unset
awaiting_operator_verification`; the other two sources print as above. **ENTSO-E
was checked here with a token, so no operator verification is outstanding for
this run.**

Per source:

| Source | Today (2026-12-19) | Tomorrow (2026-12-20) | Resolution |
| --- | --- | --- | --- |
| ENTSO-E | no data (reason 999 "No matching data found" for the day) | complete, 96 | 15 min (`PT15M`, curve A03, sequence 1) |
| SMARD | no data (the 96 rows exist, all `null`) | complete, 96 | 15 min |
| Energy-Charts | complete, 96 | complete, 96 | 15 min |

Today's ENTSO-E and SMARD gap is the publisher's, not the client's: a
day-by-day probe returned data for 2026-12-18 and 2026-12-20 and none for
2026-12-19. It is the situation ADR-0011 describes, and it shows the fallback
working: Energy-Charts alone had today. For 2026-12-18 and 2026-12-20 the three
sources returned 96 equal prices each (compared in code, counts only, no
prices recorded).

### Differences from the recorded fixtures and the open points

- **SMARD, missing index entry (Sunday).** The live index (`{"timestamps":
  [...]}`, 429 entries, newest 2026-12-14 Monday) has no entry for the week of
  2026-12-21, and its weekly file answers HTTP 404. Before the fix, the real
  client raised `PriceInvalidDataError` for 2026-12-21 and 2026-12-22. Because
  Monday's prices are requested on Sunday after 13:00, SMARD would have shown
  refresh health `error` on Sundays until SMARD adds the week. Today is
  Saturday, so Sunday's actual timing could not be observed; the index lacking
  the next week is what was confirmed. **Fixed** (below).
- **SMARD nulls.** Live, an unpublished day inside the current week is a full
  set of 96 `[timestamp, null]` rows, matching the fixtures (`week_2026-12-14`
  has a 16th with all nulls). No partially null day was live.
- **SMARD HTTP 429.** Not provoked, to avoid hammering the portal. The client
  treats it as `PriceRequestError` (retried hourly), as T-04 reported; no
  `Retry-After` handling exists for SMARD.
- **Energy-Charts shape.** Live keys are `license_info`, `unix_seconds`,
  `price`, `unit` (`"EUR / MWh"`), `deprecated`, as in the fixtures; 96 points
  900 s apart for 2026-12-19. Nulls were **not** observed (0 nulls on both
  days), so the null path stays covered by the synthetic fixture only.
- **Energy-Charts hourly shape.** For the old day 2025-06-01 the API returns 24
  points 3600 s apart (no nulls), the shape of the `hourly_day` fixture, which
  the client's resolution inference handles.
- **Energy-Charts 404.** `start=end=2026-12-21` (unpublished) returned 404 with
  the body `no content available`, exactly what the client maps to `NO_DATA`.
- **Energy-Charts HTTP 429.** Not provoked (the run stayed within 2 requests
  per minute; about 10 requests in total, spaced at least 31 s apart in the
  scripts).
- **ENTSO-E.** `A44` documents had curve type A03, resolution PT15M and 95
  points for 96 slots (A03 omits a repeated price); the client expands this as
  the fixtures do. The invalid-token answer is HTTP 401 with reason code 999,
  unchanged.

## Client fix (test first)

`smard_client._weekly_file` raised `PriceInvalidDataError` for any moment after
the newest week of the index, so a not yet published Monday was a failure.

- Red: `tests/test_smard_client.py::test_day_beyond_the_newest_week_is_not_published_yet`
  (days 2026-12-21 and 2026-12-22) with the new fixture
  `tests/fixtures/smard/index_newest_week.json`, the live index tail (weeks of
  2026-12-07 and 2026-12-14). It asserts `NO_DATA`, no intervals and that only
  the index is requested. Both cases failed with `PriceInvalidDataError`.
- Green: `_weekly_file` returns `None` after the newest week, and the caller
  skips it, so a day with no file is `NO_DATA` (the general empty-day path).
  A day before the first entry stays `PriceInvalidDataError`
  (`test_day_before_the_first_index_entry_is_invalid_data`, split from the old
  parametrized test).
- The week end is now the next Monday 00:00 Berlin (`_week_end_ms`) instead of
  the "7 days + 1 h" slack, which wrongly requested the old week's file for
  Monday's first slot. DST weeks (100 and 92 slots, 2026-10-19 and 2027-03-22
  fixtures) still pass.

## Tests

No test for `scripts/live-check`: it is an operator script that only makes
sense against real APIs, and the live run is its verification. The SMARD change
is covered as above.

## Commands and results

- Baseline `python -m pytest -q`: 410 passed.
- `python -m pytest -q`: 411 passed.
- `python -m ruff check .`: all checks passed.
- `python -m ruff format . --check`: 206 files already formatted.
- `python scripts/live-check`: see above.

## Deviations and open points

- Live check run once per condition above; Sunday's behaviour of SMARD's index
  (when the new week appears) is still unobserved and worth one look on a
  Sunday after 13:00 Berlin.
- SMARD and Energy-Charts HTTP 429, and Energy-Charts null prices, were not seen
  live.
- The ENTSO-E links in the README could not be fetched from here (HTTP 403 from
  Zendesk); they are unchanged from earlier versions.
- Two earlier file writes in this task (an ADR-0004 append and a first script
  patch) used the shell instead of the edit tool; the resulting content is the
  intended one.
