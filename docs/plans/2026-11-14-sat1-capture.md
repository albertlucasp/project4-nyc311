# Saturday 1 — Profiling, Extractor, Nightly Capture, Baseline

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** By the end of Saturday 1, a nightly GitHub Actions job captures each day's NYC 311 changes into raw Parquet artifacts, and a one-off baseline of the current state sits on the laptop. This is the earliest point history starts to accumulate.

**Architecture:** A small Python package (`src/nyc311/`) does all the extraction work. It computes a UTC capture window for a logical date, pages through Socrata with **keyset pagination** on `(:updated_at, unique_key)` with a fixed upper bound, retries transient failures, and writes untyped Parquet plus a run summary. The same code runs in two places: nightly in GitHub Actions (window mode) and once locally (baseline mode).

**Tech Stack:** Python 3.12 (3.14 would also work: on 2026-11-21 every dependency supported it), uv, httpx, pyarrow, tenacity, pytest (httpx `MockTransport` for recorded fixtures), ruff, GitHub Actions (`actions/checkout`, `astral-sh/setup-uv`, `actions/upload-artifact`, all pinned to commit SHAs).

**Spec:** `docs/design/2026-11-14-nyc311-lifecycle-design.md` (sections "Facts probed", "Approach and my calls", "Architecture", Saturday 1 row).

**Execution (mentor mode, updated 2026-11-14):** **Albert writes and runs everything.** **[A]** = Albert does it. **[C]** = Claude *explains* (goal, inputs/outputs, hints, how to check) and reviews; Albert still writes the code. `TODO(human)` = the concept pieces. Exception: Claude writes code only when Albert explicitly asks, followed by an explain-back next session (this happened once, for `scripts/profile_api.py`).

## Status (updated 2026-11-21)

- ✅ Socrata app token registered; first v3 `curl` call works. Albert understands business key vs storage key, report time vs load time, and "rewritten" ≠ "changed".
- ✅ Task 1 Step 1: `scripts/profile_api.py` written by Claude at Albert's request (run twice on 2026-11-21; see Task 1 results).
- ✅ 2026-11-21: Task 1 done. Explain-back done, two profiling runs, q5 fixed by Albert; `docs/profiling.md` drafted by Claude on request.
- ✅ 2026-11-21: findings (b) visibility lag, (e) zombies and (f) clock puzzle explained; Albert's own takeaways: "define an explicit rule" for zombies, and "standardize inside, translate at the boundary" for clocks.
- ⏭ **Next: Task 2** (the window math in Python is unaffected by puzzle (f)). **Resolve puzzle (f) before Task 3**, where the window is sent to the API.
- ⚠️ Profiling changed two assumptions. The **04:00 UTC schedule is too early** (rows visible 5.5–7 h after stamp), so revisit the schedule and OVERLAP in Task 2.
  **Artifact size** may be ~1 GB JSON on rewrite nights, so revisit private vs public and retention after Task 4.
- 🔁 Switched from the v2.1 `/resource` endpoint to the **v3 query API** (see Global Constraints).

## Global Constraints

- Dataset: **v3 query API** `https://data.cityofnewyork.us/api/v3/views/erm2-nwe9/query.json`, sent as one `query=` parameter holding a full SoQL string (`SELECT … WHERE … ORDER BY … LIMIT …`). Title: "311 Service Requests from 2020 to Present" (earliest `created_date` 2020-01-01). Business key `unique_key` (text). Never rely on `:id` or `:created_at`.
- Selected columns: **all 43 non-system fields except `location`**, plus `:updated_at`, which is stored as `_updated_at`. Raw keeps **every value as a string**; typing happens later, in dbt staging.
- Capture window for logical date D: `[D−1 04:00Z − OVERLAP, D 04:00Z)`, always in **UTC**, whatever the machine's timezone.
- Ordering: `ORDER BY :updated_at, unique_key` inside the query. Pagination is **keyset**, never `OFFSET`. The upper bound is fixed before the first page.
- Page size 50,000 by default; **the Task 3 live test confirms v3 accepts that `LIMIT`**. If it doesn't, lower `PAGE_SIZE` and note it in a comment. **App token required everywhere** (v3 returns HTTP 403 `authentication_required` without one): env `SOCRATA_APP_TOKEN`, header `X-App-Token`.
- Raw layout: `data/raw/nyc311/extract_date=YYYY-MM-DD/run_id=<UTC yyyymmddThhmmssZ>/part-00000.parquet` plus `_run.json`. Baseline goes under `data/raw/nyc311/baseline/run_id=…/`.
- Lineage columns added to every row: `_updated_at`, `_run_id`, `_logical_date`, `_extracted_at`.
- Capture schedule: cron `0 4 * * *`. Artifact name `raw-nyc311-<D>`, `retention-days: 14`.
- No secrets in git. `.env` is gitignored and `.env.example` is committed.

## Review Focus

1. **An empty window** (the publisher skipped a night): the run succeeds, writes a 0-row Parquet plus `_run.json` with `rows: 0`, and still uploads an artifact. → Task 4, `test_empty_window_writes_zero_row_file`.
2. **429/503/timeout mid-pagination:** retry with backoff and continue from the same cursor. After the attempts run out, exit non-zero, so the job fails loudly instead of uploading a partial capture as a success. → Task 3, `test_retries_then_succeeds` and `test_gives_up_after_max_attempts`.
3. **Thousands of rows sharing one `:updated_at`** (the 532k bulk rewrite): pagination must neither loop forever nor skip rows at a page boundary. → Task 3, `test_ties_across_page_boundary` and the live test.
4. **Schema drift upstream:** a selected column goes missing from a row, which is normal (Socrata omits nulls). It's written as null and never raises. → Task 4, `test_missing_keys_become_null`.
5. **The machine runs in WIB (UTC+7):** the window is still computed in UTC. → Task 2, `test_window_is_utc_regardless_of_tz`.

---

### Task 1: Profiling — what does the data actually do?

**Files:**
- Create: `scripts/profile_api.py`, `docs/profiling.md`

**Interfaces:**
- Produces: `docs/profiling.md` with written answers that Tasks 2, 3 and 6 rely on (overlap value, baseline window, artifact size).

- [x] **Step 1 (done 2026-11-14, written by Claude on request): `scripts/profile_api.py`.** Standard library + httpx only. It runs these server-side SoQL aggregates and prints each one as a small table:
  1. Row count per `:updated_at` value over the last 14 days with `count(*) > 1000` (are there bulk rewrites, how often, and how big?).
  2. Count of `:updated_at` values falling between 02:30 and 04:00 UTC per day (when do the late micro-batches land?).
  3. Status distribution, and non-closed count by `created_date` year.
  4. `closed_date < created_date` count, and future `created_date` count.
  5. `min/max(length(unique_key))`.
  6. Rows in the last full capture window (this sizes the nightly artifact).
- [x] **Step 1b [A]: explain-back** (done 2026-11-21). Albert reads the script top to bottom and explains in his own words what each `q*` function asks the API, and why `soql()` calls `raise_for_status()`. Claude asks questions; no running yet.
- [x] **Step 2 [A]: run it** (done 2026-11-21, twice; q5 timeout fixed by Albert with `count(distinct)`). `uv run --with httpx python scripts/profile_api.py | tee docs/profiling-output.txt`. Expected: six tables and no HTTP errors.
- [x] **Step 3 [A], TODO(human): write `docs/profiling.md`** (drafted by Claude at Albert's request on 2026-11-21). Answer in your own words, citing the numbers:
  - (a) Is the bulk rewrite nightly or occasional?
  - (b) What's the latest late micro-batch time you saw?
  - (c) How big will a normal night's capture be?
  - (d) Which data-quality problems will staging have to handle?
  - (e) How many non-closed requests are older than 1 year? These are the "zombies".
- [x] **Step 4 [A]: commit.** `git add scripts/profile_api.py docs/profiling-output.txt docs/profiling.md && git commit -m "docs: API profiling findings"`

**Task 1 results** (full detail in `docs/profiling.md`):
- Giant rewrites of ~540k–604k rows on Nov 14, 20 and 21, so they're **probably daily**. The nightly capture will confirm it.
- Main publish is stamped ~02:32 UTC, with follow-ups up to 03:30 UTC. **Rows became queryable 5.5–7 h after their stamp** → the 04:00 UTC schedule is too early; revisit `CAPTURE_HOUR_UTC` and `OVERLAP` in Task 2.
- Size: ~1.7 KB/row JSON. Normal night ~10k–26k rows; rewrite night ~600k rows (~1 GB JSON) → revisit artifact retention / private vs public after Task 4.
- Data quality for staging: 47,595 `closed < created`; 53,937 Closed without `closed_date`; 82,000 `closed_date` set but not Closed; statuses include Unspecified (2,872) and Cancel (1).
- 227,000 zombie requests still open from 2020–2024 → zombie policy needed (TODO(human) #4).
- `unique_key`: 23,224,669 rows = 23,224,669 distinct; always 8 chars.
- **Open puzzle (f):** `:updated_at` filters don't match the printed UTC values (~5 h shift; v2 vs v3 may differ). Resolve before Task 3.

### Task 2: Package skeleton + capture window

> **Task 2: DONE (2026-12-05). Actual progress below; the original steps further down are reference only, each annotated with its status.**
> The plan's steps assumed tests-first with `OVERLAP` decided up front. Reality, adjusted for pacing:
>
> - [x] `uv init --package --name nyc311`, Python 3.12, deps `httpx pyarrow tenacity` + dev `pytest ruff` (commits `8a8dba0`, `5483e87`)
> - [x] `src/nyc311/window.py`: `capture_window(logical_date, cutoff=time(4, 0), overlap=timedelta(0))`, written by Albert.
>       **Decision:** the 04:00 line lives as `capture_window`'s `cutoff` default, so there's no `CAPTURE_HOUR_UTC` in config (commit `c66d878`)
> - [x] `tests/test_window.py`: `test_window_for_nov_22` (overlap 0), passing
> - [x] `config.py`: `DATASET_URL` (v3 endpoint) + `PAGE_SIZE = 50_000`
> - [x] `config.py`: `COLUMNS`, the 43 names fetched from the Socrata metadata (all non-`:` fields except `location`); check `len == 43`
> - [~] `tests/test_window.py`: `test_window_is_utc_regardless_of_tz` **parked 2026-12-05**. The code is already UTC-safe
>       (`tzinfo=UTC`); this test is a regression guard. Revisit as a hands-on drill (break it, see the 7-hour shift).
> - [x] `.env.example` with `SOCRATA_APP_TOKEN=` (empty); the real token is in gitignored `.env`, loaded via `uv run --env-file .env` (commit `056739a`)
> - [x] `Makefile` with `test` and `profile` targets (commit `32e7883`). Small fix pending: line 1 should read `.PHONY: test profile`
> - [ ] commit
> - [~] `OVERLAP` value: **parked** (default 0). It returns as TODO(human) #3 when choosing a value matters
>       (Task 5, before the nightly job runs for real)

**Files:**
- Create: `pyproject.toml`, `.python-version` (3.12, pinned with `uv python pin 3.12`), `.env.example`, `Makefile`, `src/nyc311/__init__.py`, `src/nyc311/config.py`, `src/nyc311/window.py`, `tests/test_window.py`

**Interfaces:**
- Produces: `nyc311.config`: `DATASET_URL: str`, `COLUMNS: tuple[str, ...]` (43 names, in schema order), `PAGE_SIZE = 50_000`, `CAPTURE_HOUR_UTC = 4`, `OVERLAP: timedelta`.
- Produces: `nyc311.window.capture_window(logical_date: date, overlap: timedelta = OVERLAP) -> tuple[datetime, datetime]`, returning tz-aware UTC `(lower, upper)`.
- Produces: Make targets `test` (`uv run pytest -q`), `extract D=YYYY-MM-DD`, `baseline SINCE=YYYY-MM-DD`, `profile`.

- [~] **Step 1 [C]: failing tests** in `tests/test_window.py`. *Status: 1 test written by Albert (Nov 22 bounds); the tz test and both overlap tests are **parked**.*
  ```python
  def test_window_bounds():
      lo, hi = capture_window(date(2026, 11, 15), overlap=timedelta(minutes=30))
      assert hi == datetime(2026, 11, 15, 4, tzinfo=UTC)
      assert lo == datetime(2026, 11, 14, 3, 30, tzinfo=UTC)

  def test_window_is_utc_regardless_of_tz(monkeypatch):   # Review Focus 5
      monkeypatch.setenv("TZ", "Asia/Jakarta"); time.tzset()
      assert capture_window(date(2026, 11, 15), overlap=timedelta(0))[1].utcoffset() == timedelta(0)

  def test_default_overlap_is_positive():
      assert OVERLAP > timedelta(0)

  def test_consecutive_windows_overlap_not_gap():
      _, hi1 = capture_window(date(2026, 11, 14)); lo2, _ = capture_window(date(2026, 11, 15))
      assert lo2 < hi1
  ```
- [x] **Step 2 [A]: run the tests, expect failure.** *Status: done.* `uv sync && make test` → FAIL (`ModuleNotFoundError: nyc311`). Run `uv init --package` first if `pyproject.toml` doesn't exist yet. Add deps with `uv add httpx pyarrow tenacity` and `uv add --dev pytest ruff`; uv pins them in `uv.lock`.
- [x] **Step 3 [C]: implement `capture_window` and `config.py`.** *Status: done (Albert's version; `cutoff` setting replaces `CAPTURE_HOUR_UTC`).* `COLUMNS` comes from the Socrata metadata (all non-system fields except `location`).
- [~] **Step 4 [A], TODO(human): set `OVERLAP` in `config.py`.** *Status: **parked**, default 0.* Write a 3-line comment giving the value, the profiling finding it rests on (Task 1, answer b), and what a zero overlap would lose.
- [x] **Step 5 [A]: run the tests, expect a pass.** *Status: `make test` → 1 passed (3 tests parked).*
- [x] **Step 6 [A]: commit.** *Status: done.* `git commit -am "feat: package skeleton and UTC capture window"` (stage the new files first with `git add`).

### Task 3: Keyset pagination + retries

> **Task 3: actual path (follow this checklist; the original steps below are reference).**
> Warm-ups first, one idea each, output before code (pacing rule). Then the code steps, smaller than the original.
>
> **Warm-ups (watch, don't code):**
> - [x] W1. Watch paging: page 1 and page 2 of a real window with `LIMIT 3` + `OFFSET` (the command is in the 2026-12-05 session)
> - [x] W2. Watch OFFSET break: an offline Python demo where a row arrives between page 1 and page 2, so a row is skipped or repeated
> - [~] W3. *Skipped by choice (2026-12-05). The idea is folded into C1b.* The fix idea: "continue **after the last row I saw**" instead of "skip N rows" (keyset), tried by hand on the live API
>
> **Code (Albert writes; Claude explains and reviews):**
> - [x] C1a. `src/nyc311/soql.py`: `keyset_where(lower, upper)`, the window part only (`>= lower AND < upper`), test first in `tests/test_soql.py`
> - [x] C1b. Add the `cursor` parameter: "strictly after the last row seen", with ties on `:updated_at` broken by `unique_key`. **TODO(human) #1**
> - [x] C1c. `build_query(where, page_size)`: SELECT the 43 COLUMNS + `:updated_at`, ORDER BY `:updated_at, unique_key`, LIMIT
> - [ ] C2. Unit tests for `keyset_where`/`build_query` (plain string checks, no fake server yet)
> - [x] C3. `src/nyc311/fetch.py`: `fetch_pages(...)` loops pages using the cursor from the last row
> - [x] C4. Live test: page a busy 2-minute window with `page_size=1000`; distinct keys == server `count(*)`
> - [x] C5. Retries, done as an **explicit loop** in `_get_page` (Albert found the tenacity decorator unclear, 2026-12-05):
>       6 tries, waits 2/4/8/16/32 s, `_is_temporary` (Albert) decides; re-raise on permanent error or last try.
>       Tests in `tests/test_fetch.py` use a fake server (`httpx.MockTransport`) and a no-op `sleep`.
> - [ ] C6. Commit

**Files:**
- Create: `src/nyc311/soql.py`, `src/nyc311/fetch.py`, `tests/test_fetch.py`, `tests/fixtures/page_ties.json`, `tests/test_live.py`
- Modify: `pyproject.toml` (register the pytest marker `live`; deselect it by default with `addopts = "-m 'not live'"`)

**Interfaces:**
- Consumes: `config.COLUMNS`, `config.PAGE_SIZE`, `config.DATASET_URL`.
- Produces: `nyc311.soql.Cursor = NamedTuple("Cursor", [("updated_at", str), ("unique_key", str)])`.
- Produces: `nyc311.soql.keyset_where(lower: datetime, upper: datetime, cursor: Cursor | None, extra: str | None = None) -> str`, which returns the boolean expression that goes after `WHERE` (without the keyword).
- Produces: `nyc311.soql.build_query(where: str, page_size: int) -> str` → `SELECT <COLUMNS>, :updated_at WHERE <where> ORDER BY :updated_at, unique_key LIMIT <page_size>`. `fetch_pages` sends it as `params={"query": …}`.
- Produces: `nyc311.fetch.fetch_pages(client: httpx.Client, lower: datetime, upper: datetime, *, page_size: int = PAGE_SIZE, extra: str | None = None) -> Iterator[list[dict]]`. It yields non-empty pages in order and stops on a short page.
- Retry policy (tenacity): retry on `httpx.TimeoutException`, `httpx.TransportError`, and status 429/500/502/503/504. Exponential backoff 2→60 s, **6 attempts**, then re-raise.

- [ ] **Step 1 [C]: record the fixture.** `tests/fixtures/page_ties.json` holds 5 rows, where 4 share one `:updated_at` and keys are `'10000001'…'10000005'`. Build it from a real API response, keeping only `unique_key`, `status` and `:updated_at`.
- [ ] **Step 2 [C]: failing tests** in `tests/test_fetch.py`. They use `httpx.MockTransport` with a fake server that slices the fixture by the request's cursor (the fake reads the `query` parameter and parses only the `unique_key > '…'` / `:updated_at` literals it needs):
  - `test_ties_across_page_boundary`: `page_size=2` over the fixture yields all 5 keys exactly once, in order, and stops. *(Review Focus 3)*
  - `test_upper_bound_is_fixed`: every request's `query` string contains the same upper literal, even if a row with a later `:updated_at` "appears" between pages.
  - `test_retries_then_succeeds`: transport returns 503, 503, then 200 → the page is returned, with 3 requests made. *(Review Focus 2)*
  - `test_gives_up_after_max_attempts`: always 503 → raises after exactly 6 requests. Patch the wait to zero. *(Review Focus 2)*
  - `test_sends_app_token_when_set`: the `X-App-Token` header is present when the env var is set.
- [ ] **Step 3 [A]: run the tests, expect failure.** `make test` → FAIL (`ModuleNotFoundError` on `nyc311.soql`).
- [ ] **Step 4 [A], TODO(human): write `keyset_where`.** It must express: inside `[lower, upper)`, and strictly *after* the cursor in `(:updated_at, unique_key)` order, ANDed with `extra` if one is given. Things to think about: `unique_key` is text, so how does `'9'` compare to `'10'`? Profiling query 5 (min/max key length) tells you whether that bites today. Write a comment explaining why it's safe, or how you guard against it.
- [ ] **Step 5 [C]: implement `fetch_pages`** around your `keyset_where`. The cursor is taken from the last row of each page.
- [ ] **Step 6 [A]: run the tests, expect a pass.** `make test` → all unit tests pass.
- [ ] **Step 7 [C]: write the live test.** `tests/test_live.py::test_keyset_matches_server_count` is marked `live`. It picks the busiest `:updated_at` value from the last 14 days (so it lands inside a bulk rewrite), pages through a 2-minute window around it with `page_size=1000`, and asserts that the number of distinct `unique_key` values equals the server's `count(*)` for the same window.
- [ ] **Step 8 [A]: run the live test, expect a pass.** `uv run pytest -m live -q` → 1 passed. If it fails, your predicate skips or duplicates rows at ties. Debug it before going on.
- [ ] **Step 9 [A]: commit.** `git commit -m "feat: keyset pagination with retries"` (stage the new files first).

### Task 4: Parquet writer + `extract` CLI

> **Task 4: actual path (follow this checklist; the original steps below are reference).**
>
> **Warm-up (watch):**
> - [x] P0. Fetch ~12k real rows with `fetch_pages`, save them as JSON and as Parquet, compare the sizes, read the Parquet back (`scripts/demo_parquet.py`)
>
> **Code (Albert writes the TODOs; Claude scaffolds and explains):**
> - [x] P1. `writer.py`: pages → **one** Parquet file. Every value is a string (typing happens later, in staging); rename `:updated_at` → `_updated_at`;
>       add `_run_id`, `_logical_date`, `_extracted_at`. Tests: schema is all strings, a missing key becomes null, an empty window gives a 0-row file
> - [x] P2. `_run.json` next to the Parquet: run_id, window, rows, pages, started/finished
> - [x] P3. `extract.py`: `python -m nyc311.extract --logical-date D` → window → fetch → write to
>       `data/raw/nyc311/extract_date=D/run_id=<UTC stamp>/part-00000.parquet`; plus `make extract D=...`
> - [x] P3b. Progress logging (Albert's idea during the first real run, which was silent for ~40 min): Python `logging`
>       with timestamps. `extract.py` logs start (window) and end (rows, pages, folder); `fetch.py` logs one line per page,
>       plus a WARNING on every failed attempt before a retry. Logging is switched on only in `main()`, the entry point.
> - [x] P4. A real run for one day: rows in the file == server count for that window. **2026-12-05: D=2026-12-04 → 547,982 rows, 11 pages, 15m51s; file = distinct keys = receipt = server count; schema exact.**
> - [x] P5. Commit
> - The `baseline` subcommand moves to Task 6, where it's used.

**Files:**
- Create: `src/nyc311/writer.py`, `src/nyc311/extract.py` (`python -m nyc311.extract`), `tests/test_writer.py`, `tests/test_extract.py`

**Interfaces:**
- Consumes: `capture_window`, `fetch_pages`, `keyset_where`.
- Produces: `nyc311.writer.write_run(pages: Iterable[list[dict]], out_dir: Path, *, run_id: str, logical_date: date | None, window: tuple[datetime, datetime]) -> RunSummary`. `RunSummary` is a dataclass with fields `run_id, logical_date, window_from, window_to, rows, pages, started_at, finished_at, path`. It's also written as `_run.json`.
- Produces the CLI:
  - `python -m nyc311.extract window --logical-date D [--out data/raw] [--page-size N]`
  - `python -m nyc311.extract baseline --closed-since YYYY-MM-DD [--out data/raw]`

  Exit code 0 means success and 1 means any failure. On exit 1, no `_run.json` is written.
- Parquet schema: the 43 `COLUMNS` plus `_updated_at`, all `pa.string()`, then `_run_id`, `_logical_date` (string, empty for baseline), and `_extracted_at` (UTC ISO string). One file per run, written through `pq.ParquetWriter` page by page, so memory stays flat (the baseline is ~0.5–2M rows).

- [ ] **Step 1 [C]: failing tests.**
  - `test_writer.py::test_schema_is_all_strings_plus_lineage`: read back, then assert the column order and that every type is string.
  - `test_writer.py::test_missing_keys_become_null`: a row without `descriptor_2` is written with null there. *(Review Focus 4)*
  - `test_writer.py::test_empty_window_writes_zero_row_file`: an empty pages iterator gives a 0-row file plus `_run.json` with `rows == 0`. *(Review Focus 1)*
  - `test_extract.py::test_window_cli_writes_partition_path`: with a MockTransport, `window --logical-date 2026-11-15` writes `extract_date=2026-11-15/run_id=*/part-00000.parquet`.
  - `test_extract.py::test_missing_token_exits_1_with_message`: no `SOCRATA_APP_TOKEN` → exit 1, and stderr names the variable (v3 would otherwise answer 403).
  - `test_extract.py::test_failure_exits_1_without_run_json`: transport always 503 (wait patched to zero) → exit 1, no `_run.json`.
- [ ] **Step 2 [A]: run the tests, expect failure.** `make test` → FAIL.
- [ ] **Step 3 [C]: implement `writer.py` and `extract.py`.** `run_id` = UTC start time `%Y%m%dT%H%M%SZ`. The baseline's `extra` filter is `status != 'Closed' OR created_date >= '<closed-since>'`, and its window is `[1970-01-01, run start)`.
- [ ] **Step 4 [A]: run the tests, expect a pass.** `make test` → all pass.
- [ ] **Step 5 [A]: smoke-test against the real API.** `make extract D=$(date -u +%F)` → `_run.json` shows `rows` in the range profiling predicted (Task 1, answer c). Then `uv run python -c "import pyarrow.parquet as pq,glob; print(pq.read_table(glob.glob('data/raw/nyc311/extract_date=*/run_id=*/part-00000.parquet')[-1]).num_rows)"` must match it.
- [ ] **Step 6 [A]: commit.** `git commit -m "feat: parquet writer and extract CLI"` (stage the new files first).

### Task 5: GitHub repo + nightly capture workflow

> **Task 5: actual progress (2026-12-05).**
> - [x] Pre-push gate: repo goes **PUBLIC**; the platform draft that described the employer's architecture was deleted; history rewritten
>       (all commits kept; old CLAUDE.md versions + draft erased), backup `~/project4-history-backup-2026-12-05.bundle`; history scan:
>       0 employer terms, 0 token, 0 secret patterns
> - [x] Folder renamed to `~/project/project4-nyc311` (`.venv` rebuilt with `rm -rf .venv && uv sync`)
> - [x] Public repo **github.com/albertlucasp/project4-nyc311**, pushed over SSH (no `gh` CLI: Albert's choice; use the browser)
> - [x] Secret `SOCRATA_APP_TOKEN` as a **repository** secret (first try had quotes → 403 → fixed)
> - [x] `.github/workflows/capture.yml`: cron **`0 12 * * *`** (12:00 UTC, after the ~09:40 UTC visibility), manual button with
>       `logical_date`, concurrency guard, timeout 90 min, actions pinned to commit SHAs, artifact `raw-nyc311-<D>` kept 14 days
> - [x] `.github/workflows/ci.yml`: `make test` on every push/PR (first run ✅)
> - [x] First GitHub capture ✅ (logical date 2026-11-24 by typo; under 10 min on GitHub)
> - [ ] Today's window (2026-12-05) captured manually (the schedule only starts tomorrow, because the workflow was pushed after 12:00 UTC)
> - [ ] Check that the first **scheduled** run (2026-12-06 12:00 UTC) appears and succeeds

**Files:**
- Create: `.github/workflows/capture.yml`

**Interfaces:**
- The workflow has triggers `schedule: cron "0 4 * * *"` and `workflow_dispatch` with input `logical_date` (optional, default = today in UTC). It has `concurrency: capture-${{ inputs.logical_date || 'scheduled' }}` and `timeout-minutes: 45`.
- Steps:
  1. checkout
  2. setup-uv
  3. `uv sync --frozen`
  4. `uv run python -m nyc311.extract window --logical-date "$D" --out data/raw`
  5. upload-artifact: `name: raw-nyc311-${D}`, `path: data/raw`, `retention-days: 14`, `if-no-files-found: error`

  Secret: `SOCRATA_APP_TOKEN`.

- [ ] **Step 1 [A]: token into `.env`.** The token was already registered on 2026-11-14. Put it in `.env` (gitignored), then confirm with `git check-ignore -v .env`.
- [ ] **Step 2 [A]: pre-push gate.** Work through the checklist in `CLAUDE.md` "Before the first `git push`":
  - Decide the public wording about the day job.
  - Decide whether to squash history. If yes, Albert gives the explicit go-ahead before Claude proposes the commands.
  - Run `gitleaks detect --source . --log-opts="--all"` (install a pinned release first) → `no leaks found`.
- [ ] **Step 3 [C]: write `capture.yml`.** Pin every action to a full commit SHA with the version in a trailing comment.
- [ ] **Step 4 [A]: create the repo and push.** `gh repo create nyc311-lifecycle --private --source . --push` (private is fine if profiling (c) says nightly artifacts are small; otherwise `--public`). Then `gh secret set SOCRATA_APP_TOKEN < <(grep SOCRATA_APP_TOKEN .env | cut -d= -f2-)`.
- [ ] **Step 5 [A]: test with a manual run.** `gh workflow run capture.yml -f logical_date=$(date -u +%F)`, then `gh run watch` → success. Run `gh run download <run-id> -n raw-nyc311-<D> -D /tmp/check`, and confirm `_run.json` is present and `rows > 0`.
- [ ] **Step 6 [A]: commit and push.** `git add .github/workflows/capture.yml && git commit -m "ci: nightly NYC 311 capture" && git push`. Check tomorrow (or next Saturday) that the **scheduled** 04:00 UTC run has appeared in `gh run list -w capture.yml`.

### Task 6: Baseline decision + baseline pull

**Files:**
- Create: `docs/adr/0001-baseline-window.md` (**TODO(human)**)

**Interfaces:**
- ADR format: Title · Status · Context · Options · Decision · Consequences.
- Consumes: `python -m nyc311.extract baseline --closed-since D`.

- [x] **Step 1 [A], TODO(human): write the baseline ADR.** *(2026-12-12: option C, since 2025-01-01.)* Decide how far back to load **closed** requests (all non-closed requests are always included). Weigh Q1 (time-to-close trends need *some* closed history), laptop time and disk, and the fact that history before capture day can't hold status intervals anyway. Cite your profiling numbers.
- [x] **Step 2 [A]: run the baseline.** *(Done 2026-12-13: 84 chunks by created_date month, 2026-12-12 08:25 → 2026-12-13 06:57 UTC, resumed twice via receipts.)*
- [x] **Step 3 [A]: verify it.** *(2026-12-13, `scripts/verif_baseline.sql` (DuckDB): rows in files = distinct unique_key = sum of receipt rows = **7,681,324**. Live server count for the ADR filter at 07:05 UTC: 7,681,308 (16 fewer: chunks were taken over 22 h, so some old open requests closed after their chunk; the nightly runs record those closures).)*
- [ ] **Step 4 [A]: commit.** Only the ADR is committed; `data/` is gitignored. `git add docs/adr && git commit -m "docs: ADR-0001 baseline window" && git push`.
- [ ] **Step 5 [C]: update `CLAUDE.md` "RESUME HERE"** to Saturday 2. Note the first scheduled capture date and the baseline `run_id`.

**Saturday 1 is done when:** the manual capture run succeeded, the schedule is armed, the baseline is on disk, and `make test` passes.
