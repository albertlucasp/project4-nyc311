# CLAUDE.md

This file guides Claude Code (and anyone else) working in this repository. Personal working notes,
if present, are in `CLAUDE.local.md`, which is gitignored.

## Project overview

An incremental batch pipeline on **NYC 311 Service Requests** (Socrata dataset `erm2-nwe9`). The city
publishes only the current state of each request; this pipeline captures the dataset nightly and
rebuilds the history it doesn't publish: status intervals, daily backlog, time to close, and how
often the publisher re-writes rows without changing them.

```
Socrata API -> GitHub Actions (nightly capture) -> Parquet artifacts -> make pull-raw -> data/raw/
            -> DuckDB views (raw.*) -> dbt: staging -> intermediate (changes, SCD2 history) -> marts
```

**Source of truth for decisions: `docs/design/2026-11-14-nyc311-lifecycle-design.md`.** Read it
before changing behaviour. `README.md` has the findings and the reasoning behind the main choices.

Scope is deliberately limited to batch fundamentals done properly. Streaming, CDC, Spark, Iceberg and
Kubernetes are out of scope for this repo.

## Commands

Run everything from the repo root: the raw views, `meta_extract_runs.sql` and `dbt/profiles.yml`
use paths relative to it.

```bash
uv sync                               # Python 3.12; installs dev + transform (dbt) groups
cp .env.example .env                  # set SOCRATA_APP_TOKEN (never commit .env)

make test                             # unit tests, no network
make test-live                        # one test against the real API (needs the token)

make extract D=2026-12-04             # capture one logical date (what the nightly job runs)
make baseline SINCE=2025-01-01        # one-time snapshot; re-running skips finished month chunks
make pull-raw                         # download nightly artifacts into data/raw (needs `gh auth login`)

duckdb data/warehouse.duckdb -f scripts/raw_views.sql          # raw.nyc311_baseline, raw.nyc311_nightly
duckdb data/warehouse.duckdb -f scripts/meta_extract_runs.sql  # meta.extract_runs (one row per run)

uv run dbt build --project-dir dbt --profiles-dir dbt
uv run dbt source freshness --project-dir dbt --profiles-dir dbt
uv run dbt build --project-dir dbt --profiles-dir dbt --full-refresh --select int_311__history

duckdb -readonly data/warehouse.duckdb -f scripts/questions/q1_time_to_close.sql   # q1..q4

uv run ruff check src tests && uv run ruff format src tests
```

DuckDB allows **one writer**. Close any SQL client (DBeaver etc.) holding `data/warehouse.duckdb`
before `dbt build`, or it fails with a lock error.

## Architecture

### Capture (`src/nyc311/`)

| Module | Role |
|---|---|
| `config.py` | `DATASET_URL`, `METADATA_URL`, `PAGE_SIZE`, `OVERLAP` (2 days), `COLUMNS` (the 43 captured columns) |
| `window.py` | `capture_window(logical_date, overlap)`: the `:updated_at` window for one logical date |
| `soql.py` | keyset pagination predicate on `(:updated_at, unique_key)` and the query builder |
| `fetch.py` | page loop; retries 429, 500, 502, 503 and 504 with backoff, raises anything else |
| `writer.py` | one Parquet file with a fixed schema (43 columns + `_updated_at`, `_run_id`, `_logical_date`, `_extracted_at`, all strings), then the `_run.json` receipt |
| `source_contract.py` | compares `COLUMNS` with the dataset's published column list: missing column fails the run, new column logs a warning |
| `extract.py` | one nightly run: contract check, window, fetch, Parquet, receipt (last) |
| `baseline.py` | one-time snapshot in month chunks, resumable (ADR-0001) |
| `pull_raw.py` | downloads unexpired GitHub artifacts; never replaces an existing run folder |

GitHub Actions: `.github/workflows/capture.yml` runs the capture daily (cron 12:00 UTC, artifacts kept
30 days); `.github/workflows/ci.yml` runs `make test`. Both install with `--no-group transform`, so dbt
is never needed on the runner.

### Raw layout (`data/raw/nyc311/`, not in git)

```
baseline/chunk=YYYY-MM/part-00000.parquet + _run.json
extract_date=YYYY-MM-DD/run_id=YYYYMMDDTHHMMSSZ/part-00000.parquet + _run.json
```

The receipt is written last; the raw views only read runs that have one.

### dbt (`dbt/`)

| Layer | Models | Materialization |
|---|---|---|
| staging | `stg_311__requests`: typed, trimmed, flags for bad dates. Grain `(unique_key, _run_id)` | view |
| intermediate | `int_311__changes`: `row_hash` over the 43 columns, keeps first capture + real changes | table |
| intermediate | `int_311__history`: SCD2 (`valid_from`, `valid_to`, `is_current`), merge on `(unique_key, _run_id)` | incremental |
| marts | `fct_service_request`, `fct_request_status_interval`, `fct_daily_backlog`, `mon_publisher_rewrites`, `dim_agency`, `dim_date` | table |

Each folder has `_schemas.yml` (descriptions, data tests) and, where relevant, `_unit_tests.yml`.
Singular tests live in `dbt/tests/`. Sources and the freshness rule are in `models/staging/_sources.yml`.

## Rules that are easy to break

- **Raw is append-only, one folder per run.** Never overwrite or delete a run folder. A backfill means
  rebuilding from raw, never re-pulling the API.
- **`:updated_at` means "re-written", not "changed".** Real changes come from `row_hash`. Changing the
  hash formula or its column list re-labels every row as a change.
- **SCD2 is an incremental model, not `dbt snapshot`.** Its watermark is `max(_run_id)`.
  `assert_int_311__history_matches_full_rebuild` must keep passing; if it fails, rebuild with
  `--full-refresh --select int_311__history`.
- **Three clocks, kept apart:** business time (`created_date`, `closed_date`: NYC local, no time zone),
  publisher time (`_updated_at`), processing time (`_run_id`, `_logical_date`, `_extracted_at`).
  `_run_id` identifies a run; use `_extracted_at` when you need a time.
- **The business key is `unique_key` (text).** Socrata's `:`-prefixed system columns are unstable and
  are not captured.
- **Data-quality problems are flagged, not deleted** (`is_closed_before_created` etc. in staging).
- **Secrets:** `SOCRATA_APP_TOKEN` lives only in `.env` and the GitHub Actions secret of the same name.

## Status

Built and tested: capture, raw layer, dbt history and marts, source contract, freshness.
In progress: orchestration with Airflow in Docker Compose (DAGs named `d_1_nyc311_*`, a DuckDB pool of
size 1). Not built: a dashboard. If time runs short, cut in this order: dashboard, alerts, SQL linting.
Never cut tests, idempotency or the failure drills.

## Not in git

`data/` (raw Parquet and `warehouse.duckdb`), `.env`, `serving/`, `dbt/target/`, `dbt/logs/` and
`CLAUDE.local.md` exist locally but are gitignored. A fresh clone has no data: run the baseline and
captures (or `make pull-raw`) first.
