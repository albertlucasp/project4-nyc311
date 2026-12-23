-- Rules for fct_daily_backlog. Returns the rows that break one; passes when it returns nothing.
-- 1. one row per snapshot_date x agency x age_bucket (the grain)
-- 2. open_inferred is between 0 and open_requests
-- 3. no missing day between the first and last snapshot
-- 4. reconciliation: on the last day, the backlog equals the open requests in fct_service_request

select cast(snapshot_date as varchar) as snapshot_date, 'duplicate grain row' as problem
from {{ ref('fct_daily_backlog') }}
group by snapshot_date, agency, age_bucket
having count(*) > 1

union all

select cast(snapshot_date as varchar), 'open_inferred outside 0..open_requests'
from {{ ref('fct_daily_backlog') }}
where open_inferred < 0 or open_inferred > open_requests

union all

select cast(max(snapshot_date) as varchar), 'missing snapshot days'
from {{ ref('fct_daily_backlog') }}
having count(distinct snapshot_date) <> date_diff('day', min(snapshot_date), max(snapshot_date)) + 1

union all

select cast(b.snapshot_date as varchar), 'last day does not match fct_service_request'
from (
    select snapshot_date, sum(open_requests) as open_total
    from {{ ref('fct_daily_backlog') }}
    group by snapshot_date
    order by snapshot_date desc
    limit 1
) as b
where b.open_total <> (
    select count(*) from {{ ref('fct_service_request') }}
    where status not in ('Closed', 'Cancel')
)
