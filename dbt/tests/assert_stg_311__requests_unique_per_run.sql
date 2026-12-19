-- The grain of stg_311__requests: one row per ticket per run.
-- Returns every (unique_key, _run_id) pair that appears more than once. Passes when it returns nothing.

select unique_key, _run_id, count(*) as n
from {{ ref('stg_311__requests') }}
group by unique_key, _run_id
having count(*) > 1
