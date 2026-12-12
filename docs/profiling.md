# Profiling findings (2026-11-21)

Source: NYC 311 Service Requests (Socrata `erm2-nwe9`, "311 Service Requests
from 2020 to Present"), profiled with `scripts/profile_api.py` against the
v3 query API. Two runs: **08:57 UTC** and **09:37 UTC**. Raw output from the
second run is in `docs/profiling-output.txt`; numbers from the first run are
quoted here where the second run timed out.

Total rows: 23,138,125 on 2026-11-14 → **23,224,669** on 2026-11-21.

---

## (a) Rewrite pattern

**Observed.** On normal days, one publish batch writes roughly **9k–14k rows**.
Some days are bigger, like 25,763 on Nov 17. Some days have giant batches:

| Batch | First run (08:57) | Second run (09:37) |
|---|---|---|
| 2026-11-20 02:32:44 | **540,963** | **10,228** |
| 2026-11-21 02:33:06 | not visible yet | **604,173** |

Last week (2026-11-14), the live API showed 532,818 rows stamped
`2026-11-14T02:32:53`. Today only 9,140 rows still carry that stamp.

**Interpretation.** `:updated_at` keeps only the *last* write, so a giant
rewrite overwrites the previous one's stamps, and earlier batches look
"small" in hindsight. Giant rewrites happened on Nov 14, Nov 20 and Nov 21.
They are **probably daily**, but looking back through the API alone can't
prove it, because a daily rewrite of the same rows would look exactly like
this. **The nightly capture will settle it.**

**Consequence.** Every per-day count in the 14-day table is a *lower bound*
on what was written that night.

## (b) When NYC publishes, and when rows become visible

**Observed.**
- The main batch is stamped around **02:32–02:33 UTC** (09:32 WIB).
- Follow-up batches are stamped as late as **03:30:10 UTC** (Nov 18).
- Rows stamped `2026-11-21 02:33:06` and `03:20:50–59` UTC were **not
  queryable at 08:57 UTC** but were by **09:37 UTC**.

**Interpretation.** Rows can appear in the API **~5.5–7 hours after their
`:updated_at` stamp**.

**Consequence for capture.** A capture at 04:00 or 05:00 UTC would miss rows
that aren't visible yet. Because their stamp falls *before* the next window's
start, the next window would skip them too, so they'd be **lost**. Either the
capture runs much later, or the window **overlap** (TODO(human) #3) must be
larger than the visibility lag. Ideally both.

## (c) Size of a normal night

**Observed.** About **1,720–1,747 bytes per row** as JSON.

**Two scenarios, until Task 4 measures it for real.**
- *No giant rewrite that night:* ~10k–26k rows → ~17–45 MB of JSON.
- *Giant rewrite (likely daily, see (a)):* ~600k rows → **~1 GB of JSON**.

Parquet will be far smaller, but **if giant rewrites are daily, 14 days of
artifacts may not fit the 500 MB free artifact storage of a private repo.**
Decide public vs private (or a shorter retention) after Task 4 measures a
real night.

## (d) Data-quality problems staging must handle

From the 08:57 run:

| Check | Rows |
|---|---|
| `closed_date < created_date` | 47,595 |
| `status = 'Closed'` but `closed_date` is null | 53,937 |
| `closed_date` set but status not Closed | 82,000 |
| `created_date` in the future | 0 |

Statuses: Closed, In Progress, Open, Pending, Assigned, Started,
**Unspecified (2,872)**, and **Cancel (1)**.

**Consequence.** Time-to-close must exclude, **flag and count**:
- requests closed without a date, because NULL arithmetic would silently drop them;
- requests with negative durations.

Status values need a normalisation decision (what "Unspecified" and "Cancel" map to).

## (e) Zombie requests

Non-closed requests by created year (08:57 run): 2020 **57,042** · 2021
**45,962** · 2022 **36,965** · 2023 **48,485** · 2024 **38,546** · 2025
**51,537** · 2026 **211,682**.

Non-closed and created **2020–2024: 227,000**. That's a lower bound for
"older than one year", since part of 2025 also qualifies.

**Consequence.** The backlog metric needs a zombie policy (TODO(human) #4),
or these requests will dominate the "oldest open" numbers forever.

## Key uniqueness

`unique_key`: **23,224,669 rows = 23,224,669 distinct values**, always
**8 characters**. Safe to use as the business key. It's also safe to compare
as text in the keyset predicate *today*. Keep a guard in case longer keys
ever appear.

## (f) Open puzzle: timestamp comparisons

**Observed** (v2 endpoint, ~09:45 UTC, unless noted):

| Filter | Count |
|---|---|
| newest `:updated_at` as printed by the API | `2026-11-21T03:20:59.642Z` |
| `:updated_at > '2026-11-21T03:00:00Z'` | 0 |
| `:updated_at > '2026-11-21T03:00:00'` | 0 |
| `:updated_at > '2026-11-20T22:00:00'` | 0 |
| `:updated_at > '2026-11-20T21:00:00'` | 618,085 |
| window `[2026-11-20T04:00, 2026-11-21T04:00)`, **v3, 09:37** | **0** |
| same window, **v2, ~09:45** | **618,085** |

**Interpretation.**
- The clock used by `:updated_at` *filters* doesn't match the UTC values the
  API *prints*. It looks shifted by roughly 5 hours, close to New York time.
- Adding `Z` to the literal made no difference.
- v2 and v3 may also behave differently.

**Not resolved.**

**Consequence.** `capture_window` (Task 2) and the keyset predicate (Task 3)
are built entirely on these comparisons. **Pin down the exact rule with a
controlled test against v3 before writing either.**

### (f) Resolved 2026-12-05: the filter uses UTC; the Nov 21 result was a mid-publish artefact

Re-tested outside a publish (v3 with token, and v2):

| Test | Result |
|---|---|
| newest printed `:updated_at` | `2026-12-04T02:46:24.999Z` |
| v3 `:updated_at >= '2026-12-04T02:45:24'` (1 min before the newest) | **12,312**, the expected non-zero |
| same, with a `Z` suffix | 12,312 (the suffix makes no difference) |
| v2, same filter | 12,312 (v2 and v3 agree) |
| same filter, 4–6 h earlier | 547,982 (more rows, as expected) |

**Conclusion.** `:updated_at` filters compare on the same UTC clock the API prints. Nov 21's zeros
(and the "~5 h shift") were measured while a 600k-row rewrite was becoming visible. They're
reads during a publish, not a timezone rule.

**Consequences.**
- `capture_window`'s UTC bounds can be sent as literals with no translation.
- Capture must run well after the publish is visible, and verify itself (window `count(*)` vs
  rows fetched, failing loudly on a mismatch).
- One v3 call returned a transient **HTTP 400**, and the identical query succeeded on 3 retries,
  so retries are needed.

## API latency and caching (measured 2026-12-05)

Five v3 queries were sent in parallel against the window `[2026-12-03T04:00, 2026-12-04T04:00)`
(547,982 rows), each with a 600 s timeout:

| Query | Time |
|---|---|
| `count(*)` of the window | 69.9 s |
| page query identical to one sent ~1 h earlier | **2.0 s (cache hit)** |
| `ORDER BY :updated_at, unique_key LIMIT 3` | 19.6 s |
| `ORDER BY :updated_at LIMIT 3` | 19.5 s |
| no `ORDER BY`, `LIMIT 3` | 19.7 s |

Earlier the same day, one uncached page query exceeded a 120 s client timeout.

**Conclusions.**
- `ORDER BY :updated_at, unique_key` adds **no** measurable cost. Keyset ordering is fine.
- Uncached requests took ~20 s each, and one exceeded 120 s. The extractor needs a generous
  client timeout (~300 s) plus retries.
- **v3 caches identical query strings.** Keyset pages differ per cursor, so it's harmless there,
  but a repeated `count(*)` used for reconciliation can return a stale cached value. Make
  verification queries unique, or compare against the rows fetched in the same run.

## Week 1 of nightly capture (2026-12-06 → 12-12): what broke, and the fix

**Observed (GitHub Actions run list + NYC batch stamps):**

| Scheduled for (12:00 UTC) | Actually started (UTC) | Delay | Date it captured | Data |
|---|---|---|---|---|
| Dec 6 | Dec 6 20:01 | 8 h | Dec 6 | empty |
| Dec 7 | Dec 8 01:33 | 13.5 h | Dec 8 (wrong day) | empty |
| Dec 8 | Dec 8 23:17 | 11 h | Dec 8 (again) | 9.24 MB |
| Dec 9 | Dec 10 02:37 | 14.5 h | Dec 10 (wrong day) | empty |
| Dec 10 | Dec 11 05:31 | 17.5 h | Dec 11 (wrong day) | empty |
| Dec 11 | Dec 12 05:27 | 17.5 h | Dec 12 (wrong day) | 7.38 MB |

NYC stamped its batch at 02:30–02:33 UTC **every** day (Dec 4–12), including Dec 5, but the Dec 5 batch was still
invisible at 13:17 UTC that day (10+ h after its stamp) and appeared later **with its early stamp**.

**Two causes, which compound:**
1. GitHub's free scheduler started runs 8–17.5 h late, and sometimes after midnight.
2. With an empty date, the job takes the date from the moment it *starts* (`date -u +%F`), so a run delayed past
   midnight asks for the next day's (unfinished, unpublished) window, and the intended day is never asked for.

Every run was green: "success" only means "didn't crash", not "collected what was needed".

**Fix (2026-12-12, Albert's choice):** `OVERLAP = timedelta(days=2)`, so each run covers the last **3** days. Every day
is asked about by 3 runs; duplicates are expected and removed downstream (`row_hash`). This is at-least-once
capture plus dedup. Rescue runs for logical dates 2026-12-07 and 2026-12-10 cover Dec 5–10 (current state only;
the in-between states from the missed days are unrecoverable).
