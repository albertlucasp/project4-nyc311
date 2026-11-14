# Saturday 1 — Profiling, Extractor, Nightly Capture, Baseline

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** By the end of Saturday 1, a nightly GitHub Actions job captures each day's NYC 311 changes into raw Parquet artifacts, and a one-off baseline of the current state sits on the laptop. This is the earliest point history starts to accumulate.

**Architecture:** A small Python package (`src/nyc311/`) does all the extraction work. It computes a UTC capture window for a logical date, pages through Socrata with **keyset pagination** on `(:updated_at, unique_key)` with a fixed upper bound, retries transient failures, and writes untyped Parquet plus a run summary. The same code runs in two places: nightly in GitHub Actions (window mode) and once locally (baseline mode).

**Tech Stack:** Python 3.12, uv, httpx, pyarrow, tenacity, pytest (httpx `MockTransport` for recorded fixtures), ruff, GitHub Actions (`actions/checkout`, `astral-sh/setup-uv`, `actions/upload-artifact`, all pinned to commit SHAs).

**Spec:** `docs/design/2026-11-14-nyc311-lifecycle-design.md` (sections "Facts probed", "Approach and my calls", "Architecture", Saturday 1 row).

**Execution (mentor mode):** **[A]** = Albert types and runs it. **[C]** = Claude writes boilerplate for Albert to read before he runs anything. `TODO(human)` = Albert writes it and Claude reviews.

## Global Constraints

- Dataset: `https://data.cityofnewyork.us/resource/erm2-nwe9.json`. Business key `unique_key` (text). Never rely on `:id` or `:created_at`.
- Selected columns: **all 43 non-system fields except `location`**, plus `:updated_at`, which is stored as `_updated_at`. Raw keeps **every value as a string**; typing happens later, in dbt staging.
- Capture window for logical date D: `[D−1 04:00Z − OVERLAP, D 04:00Z)`, always in **UTC**, whatever the machine's timezone.
- Ordering: `$order=:updated_at, unique_key`. Pagination is **keyset**, never `$offset`. The upper bound is fixed before the first page.
- Page size 50,000 by default. App token from env `SOCRATA_APP_TOKEN`, sent as header `X-App-Token`. It's optional locally and required in Actions.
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

- [ ] **Step 1 [C]: write `scripts/profile_api.py`.** Standard library + httpx only. It runs these server-side SoQL aggregates and prints each one as a small table:
  1. Row count per `:updated_at` value over the last 14 days with `count(*) > 1000` (are there bulk rewrites, how often, and how big?).
  2. Count of `:updated_at` values falling between 02:30 and 04:00 UTC per day (when do the late micro-batches land?).
  3. Status distribution, and non-closed count by `created_date` year.
  4. `closed_date < created_date` count, and future `created_date` count.
  5. `min/max(length(unique_key))`.
  6. Rows in the last full capture window (this sizes the nightly artifact).
- [ ] **Step 2 [A]: run it.** `uv run --with httpx python scripts/profile_api.py | tee /tmp/profile.txt`. Expected: six tables and no HTTP errors.
- [ ] **Step 3 [A], TODO(human): write `docs/profiling.md`.** Answer in your own words, citing the numbers:
  - (a) Is the bulk rewrite nightly or occasional?
  - (b) What's the latest late micro-batch time you saw?
  - (c) How big will a normal night's capture be?
  - (d) Which data-quality problems will staging have to handle?
  - (e) How many non-closed requests are older than 1 year? These are the "zombies".
- [ ] **Step 4 [A]: commit.** `git add scripts/profile_api.py docs/profiling.md && git commit -m "docs: API profiling findings"`

### Task 2: Package skeleton + capture window

**Files:**
- Create: `pyproject.toml`, `.python-version` (3.12), `.env.example`, `Makefile`, `src/nyc311/__init__.py`, `src/nyc311/config.py`, `src/nyc311/window.py`, `tests/test_window.py`

**Interfaces:**
- Produces: `nyc311.config`: `DATASET_URL: str`, `COLUMNS: tuple[str, ...]` (43 names, in schema order), `PAGE_SIZE = 50_000`, `CAPTURE_HOUR_UTC = 4`, `OVERLAP: timedelta`.
- Produces: `nyc311.window.capture_window(logical_date: date, overlap: timedelta = OVERLAP) -> tuple[datetime, datetime]`, returning tz-aware UTC `(lower, upper)`.
- Produces: Make targets `test` (`uv run pytest -q`), `extract D=YYYY-MM-DD`, `baseline SINCE=YYYY-MM-DD`, `profile`.

- [ ] **Step 1 [C]: failing tests** in `tests/test_window.py`:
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
- [ ] **Step 2 [A]: run the tests, expect failure.** `uv sync && make test` → FAIL (`ModuleNotFoundError: nyc311`). Run `uv init --package` first if `pyproject.toml` doesn't exist yet. Add deps with `uv add httpx pyarrow tenacity` and `uv add --dev pytest ruff`; uv pins them in `uv.lock`.
- [ ] **Step 3 [C]: implement `capture_window` and `config.py`.** `COLUMNS` comes from the Socrata metadata (all non-system fields except `location`).
- [ ] **Step 4 [A], TODO(human): set `OVERLAP` in `config.py`.** Write a 3-line comment giving the value, the profiling finding it rests on (Task 1, answer b), and what a zero overlap would lose.
- [ ] **Step 5 [A]: run the tests, expect a pass.** `make test` → 4 passed.
- [ ] **Step 6 [A]: commit.** `git commit -am "feat: package skeleton and UTC capture window"` (stage the new files first with `git add`).

### Task 3: Keyset pagination + retries

**Files:**
- Create: `src/nyc311/soql.py`, `src/nyc311/fetch.py`, `tests/test_fetch.py`, `tests/fixtures/page_ties.json`, `tests/test_live.py`
- Modify: `pyproject.toml` (register the pytest marker `live`; deselect it by default with `addopts = "-m 'not live'"`)

**Interfaces:**
- Consumes: `config.COLUMNS`, `config.PAGE_SIZE`, `config.DATASET_URL`.
- Produces: `nyc311.soql.Cursor = NamedTuple("Cursor", [("updated_at", str), ("unique_key", str)])`.
- Produces: `nyc311.soql.keyset_where(lower: datetime, upper: datetime, cursor: Cursor | None, extra: str | None = None) -> str`, which returns the SoQL `$where`.
- Produces: `nyc311.fetch.fetch_pages(client: httpx.Client, lower: datetime, upper: datetime, *, page_size: int = PAGE_SIZE, extra: str | None = None) -> Iterator[list[dict]]`. It yields non-empty pages in order and stops on a short page.
- Retry policy (tenacity): retry on `httpx.TimeoutException`, `httpx.TransportError`, and status 429/500/502/503/504. Exponential backoff 2→60 s, **6 attempts**, then re-raise.

- [ ] **Step 1 [C]: record the fixture.** `tests/fixtures/page_ties.json` holds 5 rows, where 4 share one `:updated_at` and keys are `'10000001'…'10000005'`. Build it from a real API response, keeping only `unique_key`, `status` and `:updated_at`.
- [ ] **Step 2 [C]: failing tests** in `tests/test_fetch.py`. They use `httpx.MockTransport` with a fake server that slices the fixture by the request's cursor (the fake parses only the `unique_key > '…'` / `:updated_at` literals it needs):
  - `test_ties_across_page_boundary`: `page_size=2` over the fixture yields all 5 keys exactly once, in order, and stops. *(Review Focus 3)*
  - `test_upper_bound_is_fixed`: every request's `$where` contains the same upper literal, even if a row with a later `:updated_at` "appears" between pages.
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
  - `test_extract.py::test_failure_exits_1_without_run_json`: transport always 503 (wait patched to zero) → exit 1, no `_run.json`.
- [ ] **Step 2 [A]: run the tests, expect failure.** `make test` → FAIL.
- [ ] **Step 3 [C]: implement `writer.py` and `extract.py`.** `run_id` = UTC start time `%Y%m%dT%H%M%SZ`. The baseline's `extra` filter is `status != 'Closed' OR created_date >= '<closed-since>'`, and its window is `[1970-01-01, run start)`.
- [ ] **Step 4 [A]: run the tests, expect a pass.** `make test` → all pass.
- [ ] **Step 5 [A]: smoke-test against the real API.** `make extract D=$(date -u +%F)` → `_run.json` shows `rows` in the range profiling predicted (Task 1, answer c). Then `uv run python -c "import pyarrow.parquet as pq,glob; print(pq.read_table(glob.glob('data/raw/nyc311/extract_date=*/run_id=*/part-00000.parquet')[-1]).num_rows)"` must match it.
- [ ] **Step 6 [A]: commit.** `git commit -m "feat: parquet writer and extract CLI"` (stage the new files first).

### Task 5: GitHub repo + nightly capture workflow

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

- [ ] **Step 1 [A]: register a free Socrata app token** (NYC Open Data → Developer Settings). Put it in `.env` locally (gitignored), then confirm with `git check-ignore -v .env`.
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

- [ ] **Step 1 [A], TODO(human): write the baseline ADR.** Decide how far back to load **closed** requests (all non-closed requests are always included). Weigh Q1 (time-to-close trends need *some* closed history), laptop time and disk, and the fact that history before capture day can't hold status intervals anyway. Cite your profiling numbers.
- [ ] **Step 2 [A]: run the baseline.** `make baseline SINCE=<your ADR date>`. Expected: `_run.json` under `data/raw/nyc311/baseline/`, with `rows` ≈ non-closed count (~483k) + closed since your date.
- [ ] **Step 3 [A]: verify it.** Run `uv run python -c "…"` to count distinct `unique_key` in the baseline file. It must equal `rows` (no duplicates across pages).
- [ ] **Step 4 [A]: commit.** Only the ADR is committed; `data/` is gitignored. `git add docs/adr && git commit -m "docs: ADR-0001 baseline window" && git push`.
- [ ] **Step 5 [C]: update `CLAUDE.md` "RESUME HERE"** to Saturday 2. Note the first scheduled capture date and the baseline `run_id`.

**Saturday 1 is done when:** the manual capture run succeeded, the schedule is armed, the baseline is on disk, and `make test` passes.
