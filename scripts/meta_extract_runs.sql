-- meta.extract_runs: one row per nightly run, read straight from the receipts (_run.json).
-- Build (once; a view keeps itself up to date):  duckdb data/warehouse.duckdb < scripts/meta_extract_runs.sql
-- No receipt = the run never finished, so it is not listed: every row here is a complete run.

create schema if not exists meta;

create or replace view meta.extract_runs as
select
    run_id,
    logical_date,
    window_from,
    window_to,
    rows,
    pages,
    started_at,
    finished_at
from read_json('data/raw/nyc311/extract_date=*/run_id=*/_run.json');
