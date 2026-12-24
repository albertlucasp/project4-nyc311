# project4: nyc311-lifecycle

## What this is

An incremental batch pipeline on **NYC 311 Service Requests** (Socrata `erm2-nwe9`, ~23M rows).
It captures the dataset daily and **reconstructs the change history the city doesn't publish**:
status intervals, daily backlog, time to close.

The goal is **mid-level DE fundamentals done properly**, not a platform. A platform is a goal for
around project 10 (an earlier design draft was deleted on 2026-12-05). Don't pull its components (Kafka, CDC,
k8s, Spark, Iceberg) into this project.

**Source of truth: `docs/design/2026-11-14-nyc311-lifecycle-design.md`.** Read it before any work.

## How to work on this project

Mentor mode, not delivery mode. Guide, plan, explain, test understanding.

- **Albert writes ALL the code, scripts and boilerplate included.** Claude explains, gives
  the goal / inputs / outputs / hints / a way to check, and reviews. Read the `[C]` tags in
  `docs/plans/` as "Claude explains", never "Claude writes". Hand over one command at a time.
- **Leave `TODO(human)`** on the conceptually interesting piece. The design lists six: the
  keyset predicate, the `row_hash` columns, the window overlap, the backlog grain, the SCD2 model,
  and the baseline ADR. Write the scaffolding; don't fill those in.
- **Test understanding before advancing.** Ask the question that gates the next concept.
- **Terse by default; go deep on any confusion signal.**
- **Don't widen scope.** If something belongs to a later project, say so and park it.

## Key facts and decisions (details in the design)

- Capture: **GitHub Actions, nightly** (04:00 UTC was the first choice; **revise in Task 2**, since rows appear 5.5–7 h after their stamp), stateless per logical date, raw Parquet
  uploaded as artifacts (30-day retention since 2026-12-13). `make pull-raw` on Saturdays.
- Raw is written **once per run** (own `run_id` folder, never replaced; a date may have several runs) and is the only source of truth. Backfill = rebuild from raw,
  never re-pull the API.
- `:updated_at` means **"rewritten", not "changed"**. One night bulk-rewrote 532k rows. Real
  changes are detected by `row_hash`.
- Warehouse: DuckDB (single writer → Airflow pool of 1; the dashboard reads `serving/` exports).
- SCD2: an incremental dbt model, **not** `dbt snapshot`.
- Business key: `unique_key` (text). Socrata system columns are unstable.
- Clock model: business time ≠ publisher time (`:updated_at`) ≠ processing time.
- Cut order if time runs short: Streamlit → alerts → sqlfluff. Never cut tests, idempotency or drills.

## References

Joseph Machado's startdataengineering repos for practices; the DE Zoomcamp project list as the
market baseline to beat; production patterns from Albert's day job (reference only; see
`CLAUDE.local.md` if present).

## RESUME HERE

**Saturdays 1 and 3 DONE (2026-12-13, 2026-12-22). Saturday 2 done except the postponed cancel drill. Saturday 4 (SCD2) built; its pull + replay drill wait for Saturday (see 2026-12-23). Airflow moved to Sat 6.** Plan: `docs/plans/2026-11-14-sat1-capture.md`.
- Done: Task 1 profiling (`docs/profiling.md`, commits `26e43a5`…). Package skeleton: uv, Python 3.12, deps
  httpx/pyarrow/tenacity + dev pytest/ruff (commits `8a8dba0`, `5483e87`).
- 2026-11-21: Albert wrote `src/nyc311/window.py` (`capture_window(logical_date, cutoff=04:00, overlap=0)`) and
  `tests/test_window.py` (1 test, passing) **himself**. At his request, Claude fixed one line so `overlap` is used.
  Committed in `c66d878`.
- He ended the session exhausted. **Overlap did not land** after several explanations. Don't re-explain it at the
  start of next session; it's only needed for TODO(human) #3 (choosing its value).
- 2026-12-05: Albert added `config.py` (DATASET_URL, PAGE_SIZE, COLUMNS ×43, verified against the live metadata), `.env.example` +
  `.env` loaded via `uv run --env-file .env`, and a Makefile (`make test`, `make profile`). All committed. Parked: `.PHONY` "why",
  the timezone test (and overlap from before); all three are "protection against a bug not met yet" and didn't land in the abstract.
- **Task 3 progress (2026-12-05):** C1a–C1c (`soql.py`: `keyset_where` with cursor = TODO #1 done by Albert, `build_query`),
  C3 (`fetch.py`: `fetch_pages` loop), C4 (live test, `make test-live`), C5 (explicit retry loop + fake-server tests). 7 unit tests + 1 live.
- **Task 4 DONE (2026-12-05).** writer (fixed 47-col schema), receipt, `extract.py` (`make extract D=YYYY-MM-DD`), progress logging
  (per page, retry WARNINGs, start/end; httpx quieted). **First real capture: D=2026-12-04 → 547,982 rows, 11 pages, 15m51s;
  file = distinct keys = receipt = live server count.** 13 unit tests + 1 live.
- **Task 5 DONE (2026-12-12).** Week 1 of nightly runs exposed GitHub delays (8–17.5 h) plus run-time dating → most nights empty.
  Fixed with **OVERLAP = 2 days** (each run covers 3 days; Albert's TODO #3, with his comment in config.py). Rescue runs for 2026-12-07 and
  2026-12-10 cover Dec 5–10. Findings are in `docs/profiling.md` → "Week 1 of nightly capture".
- **Task 6 nearly done (2026-12-12).** ADR-0001 by Albert (option C: open + closed created since 2025-01-01, ~7.67M rows; humanized by
  Claude on request). `extra` filter added to keyset_where/fetch_pages. `baseline.py`: one chunk per created_date month (84, 2020-01..2026-12),
  receipt = tick, re-run skips ticked chunks; Albert wrote `chunk_filter` + `is_done`. **Resume drill passed** (Ctrl+C → re-run skipped done
  chunks). Full run started 2026-12-12 ~15:30 WIB; 64/84 chunks done when Albert left. Newspaper/shop analogies worked; overlap finally landed.
- **Saturday 2 started:** `gh` CLI installed + logged in (Albert's choice). `pull_raw.py` (download every unexpired artifact into a fresh temp
  folder → move run folders into data/raw/nyc311/; Albert wrote the write-once guard). `make pull-raw`; first real run was in progress.
- **2026-12-13 (Sunday):** baseline finished and **verified**: 7,681,324 rows = distinct keys = receipts (`scripts/verif_baseline.sql`,
  written by Claude at Albert's request after his first try mixed Parquet and receipt columns). Server now 7,681,308 (16 fewer: 22-h snapshot).
  `pull-raw` write-once drill passed (1 new, rest skipped). Lint in CI **parked** by Albert ("unnecessary for now"; ruff has 4 import-order findings).
  Write-once rule changed **per date → per run** in the design (Albert's call; GitHub runner is stateless, rescues are re-runs).
  `meta.extract_runs` DONE: a DuckDB **view** in `data/warehouse.duckdb` (schema `meta`) over every nightly `_run.json`
  (`scripts/meta_extract_runs.sql`, Albert wrote the select; start duckdb from the project root, relative paths). Concepts covered:
  ELT, OLTP vs OLAP, table metadata vs run metadata (orchestrator records vs data-level run table).
- **Next, in order:** (1) the cancel drill, **postponed by Albert 2026-12-13** ("the safety net is already built"; design says drills are never cut,
  so offer it as a Saturday warm-up): dispatch nightly-capture, cancel during page 1, confirm NO artifact, re-run, `make pull-raw`; (2) **Saturday 3 (dbt) pulled forward** (Albert, 2026-12-13): Docker + Airflow moved to Saturday 6, "add tools after pain" (at Sat 6: Docker Desktop's
  **WSL integration is off**, enable it first). **Sat 3 state:** dbt v2 (`dbt` 2.0.19 = the Fusion engine, proprietary license;
  Albert chose to keep it 2026-12-13, recorded in the design; `dbt-oss` = Apache 2.0 alternative) in `dbt/` (dbt_project.yml + profiles.yml → data/warehouse.duckdb;
  run from repo root with `--project-dir dbt --profiles-dir dbt`). `scripts/raw_views.sql` = DuckDB "external tables"
  `raw.nyc311_baseline` (7,681,324) + `raw.nyc311_nightly`, 47 cols each. Open review items: .gitignore hid dbt/, dbt must leave the
  capture install path (dependency group), raw views must keep only runs with a receipt. Also: retention raised to 30 days (done); a weekly backup copy of `data/raw` (single-copy risk); (3) `make pull-raw` every Saturday; (4) **README LAST** (skill `write-readme`).
- Parked: a readiness "sensor" (wait until today's publish is visible), for Saturday 6 / Airflow. Evidence: runs that started
  ~05:30 UTC got exact page multiples (`20261212T052716Z` = 100,000; `20261216T054152Z` = 50,000) while later runs of the same
  window got ~144k. Overlap recovered the rows; no loss.
- **2026-12-16:** DBeaver (snap, inside WSL) connected to the warehouse; disconnect before `dbt build` (DuckDB: one writer, no other
  process). Grain decided with Albert: `stg_311__requests` = one row per `(unique_key, _run_id)`. Clocks + batch vs run landed via his
  own Dec 12 rescue runs. **`stg_311__requests` + `_models.yml` + unique-per-run test written by Claude at Albert's request** (his union
  start, project1 style); his `tests/check_schema.sql` (baseline vs nightly columns) had a trailing `;`, removed. `dbt build`: 11/11 pass,
  9,655,998 rows. **Next session opens with his explain-back of that model** (why each cast, why borough 'Unspecified' → NULL, the 3 flags).
- **2026-12-19 (Sat 3):** explain-back of staging done (casts, one NULL for unknown, flag vs delete). Views = stored recipes, data stays in
  `data/raw` (landed via the BigQuery external-table comparison). **`int_311__changes` written by Albert** (TODO #2 done: 43 NYC columns,
  NULL-safe `coalesce(cast(x as varchar), '<null>')`, `lag()` per ticket by `_run_id`): 10,430,353 captures → 7,804,412 rows = 7,737,524 first
  captures + **66,888 real changes** (~2.4% of nightly rows). yml + 3 unit tests written by Claude at his request (unchanged → 1 row; real change
  kept; tickets never compared across, verified to fail without `partition by`). **Exit check met.** Next: the current-state model (latest version
  per ticket); then Sat 4 SCD2. DBeaver: if WSLg acts up, `wsl --shutdown` (two dashes) + `GDK_BACKEND=x11 dbeaver-ce`.
- **2026-12-22 (Sat 3 finished; junior checkpoint reached):** `marts/fct_service_request` = latest version per ticket, the first real **table**
  (7,737,524 rows; warehouse.duckdb 268 KB → 1.1 GB). Albert picked the ref and set materialization per folder in `dbt_project.yml`; Claude filled
  the window + yml at his request (**explain-back owed**: table vs view refresh). `dbt build` 23/23 (3 models, 17 data tests, 3 unit tests) but takes
  **3m38s**: `int_311__changes` is a view, so its tests and the mart each re-hash 10.4M rows → try it as a table. Not yet pulled: captures of
  Dec 19–21. Albert wants to finish fast; proposed split (he writes core SQL + DAG, Claude writes yml/tests/Docker), **not confirmed yet**.
- **2026-12-23 (Sat 4 in progress):** intermediate now a table (build 3m38s → ~44s). TODO #5 part 1 done by Albert: `valid_from = _updated_at`
  (chosen over closed_date, which dates only 55,028 of 66,888 changes, and _extracted_at, +15 h GitHub lag). `int_311__history` (Albert: `lead()`)
  = 7,804,412 versions, 7,737,524 current; 29/29. `fct_request_status_interval` (Albert, gaps-and-islands: running-sum `status_run`; needed 2 review
  rounds, first try had `partition by status`) = 7,793,630 periods; reopen example 69216705 Closed → Assigned → Closed. Claude wrote both models'
  yml + unit tests + rules tests (the interval unit test fails on his first-try bug). Working split in practice: he writes model SQL, Claude yml/tests.
  Open question to him (unanswered): why 66969985 shows Closed from Dec 4 2026 (first version = first capture, left-censored).
  Later on Dec 23: **`int_311__history` is now incremental** (merge on `(unique_key, _run_id)`; new versions `_run_id > max(_run_id)` +
  the current row of affected tickets, `lead()` recomputed). Claude wrote it at his request ("write the full script, then break it down");
  he removed the PART comments. Breakdown done for the `is_incremental()` filter and the `combined` CTE, shown via `dbt compile`
  (`dbt/target/compiled/...`). New exit-check test `assert_int_311__history_matches_full_rebuild` (`except all` both ways). Build 36/36, but on
  data up to Dec 18 only. Open check question (unanswered): drop `where is_current` → wrong or just slower? (just slower).
  **Saturday (Albert's call: no pull or API outside Saturdays), in this order:** (1) `make pull-raw` (Dec 19–22 artifacts waiting) → `dbt build`:
  history must actually add rows and the full-rebuild test pass = Sat 4 exit check on new data; (2) replay drill AFTER the pull: fingerprint
  `select count(*), count(*) filter (where is_current), sum(hash(h)) from main.int_311__history h` (Dec 23: 7804412 / 7737524 /
  71974426712493824163898389) → `make extract D=2026-12-10` → `dbt build` → same fingerprint = pass; ask his prediction first (rows gained;
  which model drops them = `int_311__changes`). Why after the pull: the watermark is `max(_run_id)`, so a local run newer than unpulled
  GitHub runs would hide them if it added any version (the full-rebuild test catches it; fix `--full-refresh`). Teach "late-arriving runs"
  from that after the drill. Parked: `fct_service_request` could become `select * from int_311__history where is_current`
  (one definition of current; drops the 19.6 s window).
  **Sat 5 analytics, same day (2026-12-23):** Albert chose the backlog rule (open = not Closed at END of day D, NYC midnight; "rule B")
  and was then "so tired of this analytics part", so **Claude wrote the rest at his request**: `fct_daily_backlog` (Cancel = finished;
  `open_inferred` from created/closed dates before the first captured version; zombie = open > 365 d, kept as `over 1 year`),
  `mon_publisher_rewrites` (Q4; Dec 13+ only 3–7% of rewrites are real changes), `dim_agency`, `dim_date` (complaint/location dims dropped
  as degenerate; recorded in the design), yml, a unit test (verified to fail when Cancel counts as open or the inferred part is removed),
  singular tests incl. **reconciliation** (last-day backlog 513,206 = open tickets in `fct_service_request`), and `scripts/questions/q1–q4`.
  `dbt build` 55/55 in 43 s. Not committed yet. **Explain-back owed (short):** why end-of-day, why zombies are kept, what open_inferred is.
  Still open for Sat 5: freshness + source-contract tests and the "new upstream column" drill. Committed as `eb3f212`.
  **2026-12-24 (Thu):** Sat 5 quality items done. **Freshness** on `raw.nyc311_nightly` (Albert: `loaded_at_field` =
  `cast(_extracted_at as timestamptz)`, warn 7 d / error 21 d; "error must fire before GitHub's 30-day deletion" needed 4 tries, landed via
  "missed Saturdays" + expiry-date framing; run `dbt source freshness`, PASS at 5.6 d). **Source contract:** the capture asks for exactly
  43 columns, so raw can never show a new upstream column and `assert_sources_311_schemas` only checks our own writer. New
  `src/nyc311/source_contract.py`: `compare_columns` (Albert: set differences, ignores `:`-names + `location`) + `check_source_contract`
  (Albert started, Claude finished at his request: metadata `columns[].fieldName`, missing → RuntimeError, new → WARNING; no try/except on
  purpose), called first inside the client block in `extract.py`. `tests/test_source_contract.py` (Claude) = the "new upstream column"
  drill with a fake API; verified to fail if "missing" only warns. `make test` 24 passed. **Next:** after push, read the next nightly log
  for "source contract OK" (`gh run view --log`).
  **Sat 2026-12-26 skipped (Albert); next session 2027-01-02.** One `make pull-raw` then brings both weeks (artifacts live 30 days;
  the oldest unpulled, Dec 19, expires ~2027-01-18, so pull before then).

**Before the first `git push` to GitHub (needed for the Actions capture). The repo will be PUBLIC (Albert, 2026-12-05):**
- [x] Day-job wording: keep the generic line in the design ("production patterns from my day job, reference only").
  The platform draft that described the employer's architecture was **deleted** (Albert's choice).
- [x] History: rewritten with git-filter-repo, **keeping all commits** but erasing every past version of CLAUDE.md and
  the platform draft (all 4 paths it ever had); 27 → 25 commits. Backup: `~/project4-history-backup-2026-12-05.bundle`.
- [x] Ignore rules confirmed (`.env`, `CLAUDE.local.md`, `data/`, `serving/`). Secret scan over ALL history (2026-12-05): the Socrata
  token appears in 0 commits; 0 secret-like patterns; 0 employer/system terms. (A full gitleaks run can join CI later.)

## Parked exercise (comes back when relevant)

Four questions about a CDC runbook (pause source → drain streaming job → redeploy → restart →
backfill) stay unanswered. They return in the CDC project (~P8). The text is in `CLAUDE.local.md`.
