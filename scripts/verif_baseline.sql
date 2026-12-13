-- Is the baseline complete? Run after "baseline done":  duckdb < scripts/verif_baseline.sql
-- Pass = all three numbers are equal (about 7.67M, ADR-0001).

-- 1 + 3: what is actually inside the Parquet files
select 
    count(*)                   as rows_in_files,      -- every row (every box on the shelves)
    count(distinct unique_key) as distinct_requests   -- every different request (every different label)
from 'data/raw/nyc311/baseline/*/part-00000.parquet';

-- 2: what the receipts say was written
select sum(rows) as rows_in_receipts
from read_json('data/raw/nyc311/baseline/*/_run.json');
