# NYC 311 Lifecycle

New York City publishes every 311 service request (about 23.5 million rows) as one open dataset,
but only in its **current state**. When a request moves from Open to Closed, the old status is
overwritten, so nobody outside the city can see how long requests sat in each status, how big the
backlog was last Tuesday, or which closed requests were reopened.

This pipeline captures the dataset every night and **rebuilds the history the city doesn't
publish**.

```text
nightly snapshots of current state (Socrata API, erm2-nwe9)
        -> one row per real change per request (SCD2)
        -> status intervals, daily backlog, time to close, publisher rewrite monitor
```

Built with Python 3.12 (uv, httpx, pyarrow), GitHub Actions, Parquet, DuckDB and dbt 2.0.

**Status (2026-12-30):** capture, warehouse, SCD2 history and marts are done and tested
(24 unit tests, 55 dbt checks, all green). Orchestration with Airflow in Docker is in progress,
and there is no dashboard yet. History starts on 2026-12-04, the first capture.

---

## Pipeline

```mermaid
flowchart LR
    API["NYC Open Data<br/>Socrata API"]

    subgraph GHA["GitHub Actions, nightly"]
        direction TB
        C1["source contract check"]
        C2["3-day window<br/>keyset pagination, retries"]
        C3["Parquet + _run.json receipt<br/>artifact kept 30 days"]
        C1 --> C2 --> C3
    end

    subgraph RAW["data/raw (append only)"]
        direction TB
        R1["baseline: 7,681,324 rows<br/>one-time snapshot"]
        R2["one folder per run<br/>never overwritten"]
    end

    subgraph DBT["dbt on DuckDB"]
        direction TB
        D1["stg_311__requests (view)<br/>typed, flagged"]
        D2["int_311__changes<br/>row_hash: keep real changes only"]
        D3["int_311__history<br/>SCD2, incremental merge"]
        D4["marts<br/>status intervals, daily backlog,<br/>current state, rewrite monitor"]
        D1 --> D2 --> D3 --> D4
    end

    API --> GHA
    GHA -->|"make pull-raw"| RAW
    RAW -->|"DuckDB views over Parquet"| DBT
    D4 --> Q["scripts/questions<br/>Q1 to Q4 in SQL"]
    AF["Airflow (in progress)"] -.-> RAW
    AF -.-> DBT
```

Raw is the only source of truth. Every run writes its own folder and nothing is ever replaced, so
any table downstream can be rebuilt from raw without calling the API again.

---

## What the data shows

From 13 nightly runs (logical dates 2026-12-04 to 2026-12-18) on top of the baseline.

| Finding | Number |
|---|---|
| Nightly rows captured vs real changes found | 2,749,029 rows, **66,888 real changes (2.4%)** |
| Rows the publisher re-wrote vs really changed, Dec 13 to 17 | 585,701 re-written, **29,213 changed (about 5%)** |
| Open backlog at the end of Dec 17 | **513,206** requests |
| ...of which open for more than a year | **275,538 (54%)**; Transportation 72%, Housing 12% |
| Requests that went backwards (Closed, then Assigned) | **7**, all stamped 02:30 to 02:31 UTC |

All seven reopens are stamped within two minutes of each other, close to when the city's nightly
bulk rewrites were stamped during profiling (02:32 to 02:33 UTC). That points to a batch job on the
city's side rather than people reopening tickets, though the data can't prove it.

Each of the four design questions has a query in `scripts/questions/`: time to close (Q1), backlog
by age (Q2), time in status and reopens (Q3), rewrites vs changes (Q4).

---

## Four problems worth reading about

The pipeline running is the easy part. These needed a decision.

<details>
<summary><b>1. "Updated" doesn't mean changed</b></summary>

The obvious way to pull only new data is to filter on the dataset's `:updated_at` column. Profiling
showed why that alone is misleading: on single nights the city re-stamps over half a million rows
(532,818 on Nov 14, 540,963 on Nov 20, 604,173 on Nov 21), almost all of them unchanged.

So `:updated_at` is used only to decide **what to download**, and each row gets a `row_hash`: an
md5 over the 43 business columns, NULL-safe, ignoring the capture's own metadata. A capture is kept
only when its hash differs from the previous capture of the same request. That turns 10,430,353
captured rows into 7,804,412 versions: one first version per request plus 66,888 real changes.

`mon_publisher_rewrites` measures this every day: from Dec 13, only 3 to 7% of re-written rows
actually changed.

</details>

<details>
<summary><b>2. GitHub's scheduler runs late, so every run is stateless and overlaps</b></summary>

The first week of nightly runs mostly captured nothing. GitHub's free scheduler started the 12:00
UTC job 8 to 17.5 hours late, sometimes after midnight, so a run dated itself to the wrong day and
asked for a day that hadn't been published yet. Rows also only become visible in the API 5.5 to 7
hours after their timestamp.

The fix keeps each run **stateless per logical date**: no watermark is stored between runs, and
each run covers its own day plus the two days before (`OVERLAP = 2 days`). Every day is therefore
captured three times. The duplicates cost nothing, because the `row_hash` step drops unchanged
repeats. Rescue runs for missed days are just more runs; raw is written once per run, never per
date. Details in `docs/profiling.md`.

</details>

<details>
<summary><b>3. History as an incremental dbt model, not <code>dbt snapshot</code></b></summary>

`dbt snapshot` stamps changes with the time dbt ran. That means the history can't be rebuilt from
raw, and replaying an old capture would record a change that never happened. Instead,
`int_311__history` is an incremental model over the change log. Each build takes the runs newer
than the table's latest `_run_id`, adds them, and closes the previous current version of every
affected request (`valid_to`), merging on `(unique_key, _run_id)`.

`valid_from` is the publisher's timestamp of the first capture showing the version. It is the
earliest clock that exists for every change, and it is never early: of 55,028 closings, none was
published before its `closed_date`, and the median lag is 41.7 hours.

A singular test, `assert_int_311__history_matches_full_rebuild`, recomputes the whole history from
scratch on every build and fails if the incremental table differs by a single row.

</details>

<details>
<summary><b>4. What "open on day D" means</b></summary>

A request with periods Closed, then Assigned from 09:30 on Dec 16, then Closed again from 09:31 on
Dec 17, is open for part of Dec 17. Counting it as open "at any moment of the day" would also count
tickets opened and closed the same day as backlog. `fct_daily_backlog` uses an **end-of-day
snapshot** instead: a request is open on day D if it is in any status except Closed or Cancel at
midnight New York time ending D. Each request counts once per day.

Two policies follow from the data:

- **Zombies are kept, not dropped.** Over half the backlog has been open for more than a year, and
  the city rarely touches those rows. They sit in an `over 1 year` bucket with `is_zombie`, so a
  chart can hide them without the table losing them.
- **Before a request's first capture, the city's own dates decide.** For the days before we first
  saw a request, `created_date` and `closed_date` say whether it was open. Those counts are kept
  separately in `open_inferred` (up to about 5% of a day's count) instead of being mixed in silently.

A reconciliation test checks that the last day's backlog equals the open requests in the
current-state table: 513,206 on both sides.

</details>

---

## Data quality

| Layer | What it catches |
|---|---|
| Source contract, at capture | The capture asks the API for a fixed list of 43 columns, so a new upstream column would never appear in raw. Before fetching, each run compares that list with the dataset's published column list: a missing column fails the run, a new one logs a warning. |
| Receipts | A run's `_run.json` is written last. Raw views only read runs that have one, so a half-finished run is invisible. |
| Source freshness | `dbt source freshness` warns when the newest capture is 7 days old and errors at 21, before GitHub deletes artifacts at 30. |
| Staging flags | 47,063 requests closed before they were created, 6,041 Closed without a date, 82,597 dated but not Closed. Flagged, counted and excluded from time-to-close, never deleted. |
| dbt tests | 40 data tests (grain, not null, accepted values, relationships, interval rules, reconciliation, full-rebuild equality) and 6 unit tests on hand-made inputs. |
| Python tests | 24 unit tests: capture window, keyset pagination, retries against a fake server, the fixed Parquet schema, baseline chunks, the write-once guard, the source contract. One more live test calls the real API. |

---

## Running it

Prerequisites: [uv](https://docs.astral.sh/uv/), the DuckDB CLI, the GitHub CLI logged in
(`gh auth login`, used by `make pull-raw`), and a free Socrata app token from an NYC Open Data
account.

```bash
git clone https://github.com/albertlucasp/project4-nyc311.git && cd project4-nyc311
uv sync
cp .env.example .env              # set SOCRATA_APP_TOKEN
make test                         # unit tests, no network

make baseline SINCE=2025-01-01    # one-time snapshot (several hours; a re-run skips finished months)
make extract D=2026-12-04         # capture one logical date by hand, same code as the nightly job
make pull-raw                     # download the nightly captures from GitHub Actions artifacts

duckdb data/warehouse.duckdb -f scripts/raw_views.sql           # raw.* views over the Parquet files
duckdb data/warehouse.duckdb -f scripts/meta_extract_runs.sql   # meta.extract_runs, one row per run
uv run dbt build --project-dir dbt --profiles-dir dbt
uv run dbt source freshness --project-dir dbt --profiles-dir dbt
duckdb -readonly data/warehouse.duckdb -f scripts/questions/q2_backlog.sql
```

`make pull-raw` downloads from this repository's workflow runs (`REPO` in `src/nyc311/pull_raw.py`).
DuckDB allows one writer at a time, so close any SQL client holding `data/warehouse.duckdb` before
`dbt build`.

---

## Limitations

- **History starts on 2026-12-04.** A request's first version starts when it was first captured,
  not when it entered that status, so time-in-status leaves out the first period of older requests.
  With two weeks of history, long periods are still under-represented.
- **`valid_from` is publish time,** at or after the real change (median 41.7 h after a closing).
- **Hard deletes are invisible.** A request the city deletes never shows up in an `:updated_at`
  pull; a weekly full key scan would catch it.
- **Closed requests before 2025 are not loaded** (ADR-0001), so time-to-close starts in 2025.
- **Raw lives on one laptop,** plus 30 days of GitHub artifacts. There is no second copy yet.
- **Runs are started by hand** until the Airflow DAG lands. The replay drill (re-capture an old
  date, expect no change in history) runs with the next pull.
- **dbt 2.0 (the Fusion engine) is not open source.** Switching to the Apache-licensed `dbt-oss`
  hasn't been tried.

---

## Further reading

- `docs/design/2026-11-14-nyc311-lifecycle-design.md`: goals, non-goals, architecture, the plan
- `docs/profiling.md`: what the API actually does, and the first week of nightly capture
- `docs/adr/0001-baseline-window.md`: how much closed history to load, and why
