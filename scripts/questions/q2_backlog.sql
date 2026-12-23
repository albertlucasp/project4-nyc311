-- Q2. Open backlog per agency on the last captured day, by age bucket (zombies shown separately).
-- Run: duckdb -readonly data/warehouse.duckdb -f scripts/questions/q2_backlog.sql
-- For the trend, drop the last-day filter and group by snapshot_date instead.

pivot (
    select a.agency_name, b.age_bucket, b.open_requests
    from main.fct_daily_backlog as b
    inner join main.dim_agency as a using (agency)
    where b.snapshot_date = (select max(snapshot_date) from main.fct_daily_backlog)
)
on age_bucket in ('0-7 days', '8-30 days', '31-90 days', '91-365 days', 'over 1 year')
using sum(open_requests)
order by "over 1 year" desc nulls last;
