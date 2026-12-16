create schema if not exists raw;

create or replace view raw.nyc311_baseline as
select * from read_parquet('data/raw/nyc311/baseline/*/part-00000.parquet', hive_partitioning=false)
where _run_id in (select run_id from read_json('data/raw/nyc311/baseline/chunk=*/_run.json'));

create or replace view raw.nyc311_nightly as
select * from read_parquet('data/raw/nyc311/extract_date=*/run_id=*/part-00000.parquet', hive_partitioning=false)
where _run_id in (select run_id from read_json('data/raw/nyc311/extract_date=*/run_id=*/_run.json'));