# project4 design — NYC 311 lifecycle: an incremental batch pipeline that builds history the city doesn't publish

## Context

Albert re-scoped after the platform design ("lumbung") was approved. His real goal right now is
**mid-level DE**, and a platform is a ~10th-project goal. Building one now skips the fundamentals.
So project4 becomes **one batch pipeline, built correctly**, on real public data that changes.

References, ranked by role:
1. **Joseph Machado (startdataengineering)**: engineering practices. `de_project` (bronze/silver/gold,
   dim/fct, run metadata, pytest, CI/CD), `data_engineering_best_practices` (interface views, DQ,
   unit + integration tests), `idempotent-data-pipeline`, `design_pattern_facts_dims_workshop`,
   `e2e_datapipeline_test`. Gap: the data is fake and small.
2. **DE Zoomcamp export (1,014 projects, 2025–2026)**: the market baseline. 87% batch-only, 77% GCP,
   with dbt / BigQuery / Airflow / Kestra the standard stack. CDC 3, Iceberg 4, k8s 0. The typical
   project does a **full load once, has no incremental logic, keeps no history, and never handles
   records that change.** That is the gap project4 targets.
3. **Production patterns from my day job** (reference only; no code, names or data copied).
   Incremental pull by modified time, latest-state dedup via `ROW_NUMBER`, checksum change
   detection, per-layer sanity checks, and `d_1_*` DAG naming.

The data source was chosen by Albert: **NYC 311 Service Requests** (Socrata dataset `erm2-nwe9`).

## Facts probed from the live API (2026-11-14)

- Dataset title: **"311 Service Requests from 2020 to Present"**. The earliest `created_date` is 2020-01-01; the
  2010–2019 requests are a separate dataset that is out of scope (all closed, so they never change).
- API: the **v3 query endpoint** needs an app token (HTTP 403 without one). The older v2.1
  `/resource/erm2-nwe9.json` still answers without a token, but the portal documents v3, so v3 is used.
- **23,138,125 rows.** Statuses: Closed 22.66M, In Progress 289k, Open 98k, Pending 63k,
  Assigned 25k, Started 4.6k, Unspecified 2.9k, Cancel 1.
- In the last 24h, **545,354 rows** had `:updated_at` bumped, and **432,491 of them were created
  more than 30 days ago**.
- **532,818 of those rows share one identical `:updated_at`** (02:32:53Z). That is a nightly bulk
  rewrite. Most of those rewritten rows have a `resolution_action_updated_date` that is months old,
  so they did not really change. About 12.5k rows arrived in separate later micro-batches.
- `:created_at` reflects the publish batch, not the request. Socrata system columns are unstable,
  so the **business key is `unique_key`** (a text column).
- `resolution_action_updated_date` is truncated to the day (`T00:00:00`).
- **The dataset publishes current state only.** No status history exists publicly.

## Profiling findings (2026-11-21) and what they change

Full detail: `docs/profiling.md`.

| Finding | Changes |
|---|---|
| Giant rewrites (~540k–604k rows) on Nov 14, 20, 21; probably daily | `row_hash` change detection is essential, not optional |
| Rows queryable **5.5–7 h after** their `:updated_at` | capture hour and `OVERLAP` must cover the lag (Task 2) |
| ~1.7 KB/row JSON; rewrite nights ~600k rows | decided 2026-12-13: repo public; artifacts kept **30 days** (Parquet is 3–28 MB per run, not ~1 GB) |
| 47,595 negative durations; 53,937 Closed without date; 82,000 dated but not Closed | staging flags and counts these; time-to-close excludes them on purpose |
| 227,000 requests still open from 2020–2024 | explicit zombie policy for the backlog (TODO(human) #4) |
| `unique_key` unique, always 8 chars | confirmed as the business key |
| **Open:** `:updated_at` filters vs printed UTC look ~5 h shifted | must be resolved before Task 3 builds queries |

## The problem (real, non-fictional)

*How well does NYC respond to residents' requests, where do requests stall, and is it improving?*

1. Time to close per agency × complaint type × borough × month (median, p90). Historical data
   answers this.
2. **Open backlog per agency per day, by age bucket.** Needs daily snapshots, which the city
   doesn't publish.
3. **Time spent in each status; requests that go backwards (closed → open).** Needs change
   history, which the city doesn't publish.
4. Meta-question: how many rows does the publisher *rewrite* vs *really change* per day?

Q2 and Q3 can only be answered because this pipeline captures change over time. That's the
project's story: *"the city publishes current state; my pipeline reconstructs its history."*
History starts on the first capture day, and the docs will say so honestly.

## Goals / non-goals / anti-goals

**Goals:** correct incremental extraction; idempotent re-runs and backfills; latest-state and
SCD2 history; dim/fact marts with explicit grains; data tests plus unit tests; CI; reproducible
`make up`; decision records; every core concept typed by Albert (`TODO(human)`).

**Non-goals:** Kafka, CDC, Spark, k8s, cloud, streaming. Those belong to later projects. Also out:
a polished BI product.

**Anti-goals:** a full reload every night; history bloated with fake changes; a tutorial-shaped
repo; copied code from any reference; secrets in git.

## Approach and my calls (correct any)

- **Local-first, zero cost: DuckDB as the warehouse.** Machado-style fast feedback. Moving to
  BigQuery is a later project. The dbt adapter swap is part of that project's story.
- **dbt v2** (the `dbt` package, with its built-in DuckDB adapter) for staging → intermediate → marts; SCD2 as an
  incremental model (see below). *Changed 2026-12-13 (Albert):* the first version said dbt-duckdb (dbt Core v1). v2 is
  the new default and gets new features first. It's the free edition under dbt Labs' own license (`dbt-oss` is the
  Apache 2.0 edition of the same v2). Known v2 DuckDB gaps (dbt#14393): no `external_location` sources and no
  `materialized='external'`, so raw is exposed as DuckDB views over `read_parquet()` and exports use `COPY`. dbt lives in
  its own dependency group so the nightly capture never installs it.
- **Python extractor** (`httpx` + `pyarrow`) writing raw **Parquet**, plus a run-metadata table.
- **Capture runs in GitHub Actions; transformation runs on the laptop.** This was Albert's choice:
  the API only serves current state, so a missed day is lost forever, and the laptop sleeps six
  days a week. A scheduled workflow runs **daily** (04:00 UTC was the first choice, but **profiling on
  2026-11-21 showed rows become queryable 5.5–7 h after their stamp, so the hour gets revised in Task 2**) and uploads raw Parquet as artifacts with **14-day retention**.
  On Saturday, `make pull-raw` downloads the week's captures. The app token is stored as a
  GitHub Actions secret. Missed or failed days are re-run with `workflow_dispatch` and a
  `logical_date` input. The repo can stay private if Saturday 1's size check shows daily
  artifacts are small: the free tier gives 2,000 min and 500MB of artifact storage.
  Scheduled workflows are disabled after 60 days without a commit, which weekly commits prevent.
- **Extraction is stateless per logical date D.** The window is
  `:updated_at ∈ [D−1 04:00Z − overlap, D 04:00Z)`, and the upper bound is fixed when the run
  starts. Overlapping rows are expected and get deduped downstream by `(unique_key, row_hash)`.
  No watermark is stored between runs.
- **Baseline (once, from the laptop):** a full snapshot of every non-closed request (about 483k;
  most are *never* refreshed by the publisher) plus closed requests in a bounded window. This is
  what the backlog metric starts from. The window size is ADR TODO(human) #6.
- **Raw is the only source of truth, and everything downstream is rebuildable from it.** Each
  **run** writes its own `run_id` folder, and no folder is ever overwritten or replaced (`make pull-raw`
  skips any run folder already on the laptop). A logical date may have several runs: the 3-day overlap
  covers each day three times, and rescue runs re-capture missed days. Downstream dedup (`row_hash`)
  removes the repeats. "Backfill" therefore means **re-running transforms over captured raw**, never
  re-pulling the API.
  *Changed 2026-12-13 (Albert):* the first version said "written once per logical date; a re-run is a
  no-op unless `--force`". Week 1 showed why that can't hold: the GitHub runner starts empty, so it
  can't see earlier captures, and the rescue runs for Dec 7 and Dec 10 were exactly the re-runs that
  rule would have blocked. Write-once moved from per date to per run.
- **SCD2 is an incremental dbt model built from `int_311__changes`, not `dbt snapshot`.** A
  snapshot stamps run time, can't be rebuilt from raw, and turns a replay of an old date into a
  fake change. Writing the incremental model teaches more. Which timestamp `valid_from` should use
  is TODO(human) #5.
- **Airflow** in Docker Compose (same tool as his job and Machado's repos) runs the *local*
  transforms. DAGs are named `d_1_nyc311_<layer>`. DuckDB is single-writer, so DuckDB-writing
  tasks share a **pool of size 1**.
- **Dashboard (Streamlit) reads an exported copy** of the marts (`make publish` writes
  `serving/*.parquet`). It never opens the working DuckDB file, because DuckDB refuses readers
  while a writer holds it.
- **Known limits, documented in the README:** hard deletes upstream are invisible to an
  `:updated_at` pull (a weekly full `unique_key` scan is a stretch drill); history starts on the
  first capture day.
- **Timebox: about 7 Saturdays, an estimate.** If time runs short, cut in this order: Streamlit
  (replace with a SQL/markdown report), then alerts, then sqlfluff. Tests, idempotency and drills
  are never cut.
- Free **Socrata app token**, kept in `.env` and gitignored. `.env.example` is committed.
- pytest, ruff, sqlfluff, pre-commit + gitleaks, GitHub Actions CI. (pre-commit parked 2026-12-13; gitleaks kept as a CI step to add.)
- Project name: `nyc311-lifecycle` (rename of the directory is optional; it's Albert's call).

## Architecture

```
Socrata v3 query API  /api/v3/views/erm2-nwe9/query.json   (query=SoQL, app token required)
   │  extract: watermark on :updated_at with an overlap window; KEYSET pagination ordered by
   │           (:updated_at, unique_key), not OFFSET; resumable; any number of runs per logical date
   ▼
RAW   data/raw/nyc311/extract_date=YYYY-MM-DD/run_id=…/part-*.parquet   (immutable, append-only)
      + meta.extract_runs(run_id, logical_date, watermark_from/to, rows, pages, status)
   ▼   dbt v2 (DuckDB adapter)
STAGING      stg_311__requests: typed, normalised status/borough, dedup within run
INTERMEDIATE int_311__changes: row_hash over business columns; keep a row only if its hash
             differs from the last known hash for that unique_key (= real change log)
HISTORY      int_311__history (SCD2, incremental model over changes) → valid_from / valid_to
MARTS        fct_service_request (1 row / request, current)        dim_agency
             fct_request_status_interval (1 row / request / status) dim_date
             fct_daily_backlog (agency × day × age bucket)
             mon_publisher_rewrites (per day: rewritten vs really changed)
   ▼
Streamlit dashboard (read-only)
─────────────────────────────────────────────────────────────────────────────
Airflow (compose): d_1_nyc311_extract → d_1_nyc311_transform; backfill by logical date
Quality: dbt tests (unique, not_null, accepted_values, relationships, freshness),
reconciliation (API count vs raw vs staging per run), source-contract test (expected columns)
```

**Clock model (kept from before):** business time (`created_date`, `closed_date`,
`resolution_action_updated_date`) ≠ publisher time (`:updated_at`) ≠ processing time
(`extract_date`, `run_id`). Marts use business time. Extraction uses publisher time. Debugging
uses processing time.

## What Albert writes himself (`TODO(human)`)

1. **Keyset pagination predicate.** `unique_key` is *text*, so think about ordering (the builder
   check confirmed `:updated_at` equality + text comparison works; all keys are 8 digits today).
2. **The column list for `row_hash`.** Which columns count as a "real change", and why the system
   columns are excluded.
3. **The window overlap**, and why a zero overlap loses rows.
4. **The grain of `fct_daily_backlog`**, what "open on day D" means using SCD2 intervals, and
   the zombie-request policy (requests open for years that the publisher never refreshes).
   *Done 2026-12-23.* Albert chose the rule: open on day D = any status except Closed at the **end of
   D** (midnight New York time), one count per request per day. At his request Claude wrote the model and
   the remaining policies: Cancel counts as finished; before a request's first captured version,
   `created_date` / `closed_date` decide (`open_inferred`, 0–5% of a day); requests open more than 365 days
   are zombies, kept in an `over 1 year` bucket with `is_zombie` (275,538 of 513,206 open on Dec 17, 54%).
   Dims trimmed: `dim_complaint_type` and `dim_location` dropped, because the source has no extra
   attributes for them (they stay as degenerate columns on the facts); `dim_agency` and `dim_date` built.
5. **The SCD2 incremental model**: the `valid_from` timestamp choice, and the interval logic that
   produces status durations.
6. **The baseline decision** (how far back to load closed requests), written as an ADR.

## Plan by Saturday (~7 Saturdays)

**It's a ramp, not a jump.** Saturdays 1–3 are the **junior baseline done properly**: API →
raw → staging → current-state mart, with tests and CI. The project is a complete, presentable
checkpoint after Saturday 3. Saturdays 4–7 add the **mid-level layer**: history (SCD2),
grain-explicit facts, reconciliation, orchestrated rebuilds and documented decisions.

**Capture goes first, because history only accumulates from the first capture day.**

| Sat | Deliverable | Exit check | Drill |
|---|---|---|---|
| 1 | Short **profiling** (`docs/profiling.md`): rewrite pattern across 14 days of `:updated_at` batches, daily row volume and Parquet size, key and status sanity. Minimal repo + **stateless extractor** (keyset pagination, fixed upper bound, retries) with unit tests on recorded fixtures + **nightly GitHub Actions capture** + **baseline** pull | first scheduled run uploads an artifact; baseline written under `data/raw/` | — |
| 2 | `make pull-raw`, raw layout + `meta.extract_runs`, write-once guard (per run, in pull-raw), ~~Docker Compose + Airflow skeleton~~ (moved to Sat 6, 2026-12-13: nothing to orchestrate before dbt exists), ~~pre-commit + CI lint~~ (parked 2026-12-13); CI tests ✅ (`ci.yml`); gitleaks still open as its own item | a second `make pull-raw` adds only new run folders and never replaces one (done 2026-12-13) | kill mid-pagination → re-dispatch → no gap or duplicate after dedup |
| 3 | dbt staging + `row_hash` change detection + current-state model; tests. **Junior-baseline checkpoint.** | a fixture where the same rows reappear unchanged yields **0** changes | — |
| 4 | SCD2 incremental model + status-interval fact | 7+ captured days; status changes visible as intervals; full rebuild from raw = incremental result | replay an old date → SCD2 unchanged |
| 5 | Marts + dims + backlog fact (with a zombie-request policy); reconciliation + freshness + source-contract tests | Q1–Q4 answerable in SQL | new upstream column → contract test flags it |
| 6 | Docker Compose + Airflow (moved here from Sat 2), DAGs `d_1_nyc311_*` for local transforms (pull-raw → dbt build → publish), DuckDB pool, failure alert stub; Streamlit on `serving/` | rebuilding all captured dates from raw is clean; a re-run changes nothing | two writers at once → lock error → explain the pool |
| 7 | README (problem → architecture → how to run → findings → limits), ADRs, data dictionary, drill logs | a stranger runs it from the README | — |

## Roadmap after project4 (draft; revisit after each project)

P5 cloud: same pipeline on GCP (BigQuery, GCS, Terraform, CI/CD deploy) → P6 Spark at volume
(full 23M backfill or TLC trips) → P7 streaming (Kafka/Redpanda) → P8 CDC (Debezium) →
P9 lakehouse (Iceberg) + observability → ~P10 platform on k8s (**lumbung**, the earlier design,
kept as the target).

## Verification

- Each Saturday's exit check is the test for that Saturday.
- End state: nightly capture has run for 14+ days → `make pull-raw` → full rebuild from raw →
  `dbt build` is green → reconciliation passes → the rewrite monitor reports rewritten vs really
  changed rows per day → dashboard answers Q1–Q4.
- Idempotency: re-running transforms for any date, or rebuilding everything from raw, leaves the
  SCD2 table and marts unchanged (checked by row counts plus a hash of the mart tables).
  Re-running capture for an already-captured date is a no-op.
