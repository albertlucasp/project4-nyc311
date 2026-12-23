-- Rules for fct_request_status_interval. Returns the rows that break one; passes when it returns nothing.
-- 1. one row per ticket per period start (the grain)
-- 2. every ticket has exactly one open period (status_to is NULL)
-- 3. every closed period ends after it starts

select unique_key, 'two periods start at the same time' as problem
from {{ ref('fct_request_status_interval') }}
group by unique_key, status_from
having count(*) > 1

union all

select unique_key, 'not exactly one open period' as problem
from {{ ref('fct_request_status_interval') }}
group by unique_key
having count(*) filter (where status_to is null) <> 1

union all

select unique_key, 'status_to is not after status_from' as problem
from {{ ref('fct_request_status_interval') }}
where status_to <= status_from
