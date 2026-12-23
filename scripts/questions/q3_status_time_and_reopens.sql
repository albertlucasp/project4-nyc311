-- Q3a. Time spent in each status (finished periods only), in hours.
-- A ticket's first period starts when we first captured it, not when the status began. For tickets
-- created after capture started (Dec 4, 2026) the real start is known: created_date. Older tickets'
-- first periods are left out, because their length would be too short.
-- Only periods that ended inside the capture window count, so long ones are under-represented until
-- more weeks are captured (Dec 2026: two weeks of history).
-- Run: duckdb -readonly data/warehouse.duckdb -f scripts/questions/q3_status_time_and_reopens.sql

with periods as (
    select
        i.*,
        r.created_date at time zone 'America/New_York' as created_at,
        row_number() over (partition by i.unique_key order by i.status_from) as period_number
    from main.fct_request_status_interval as i
    inner join main.fct_service_request as r using (unique_key)
),

measurable as (
    select
        status,
        case when period_number = 1 then created_at else status_from end as started_at,
        status_to
    from periods
    where status_to is not null
      and (period_number > 1 or created_at >= timestamptz '2026-12-04 00:00:00 America/New_York')
)

select
    status,
    count(*) as finished_periods,
    round(median(date_diff('minute', started_at, status_to)) / 60.0, 1) as median_hours,
    round(quantile_cont(date_diff('minute', started_at, status_to), 0.9) / 60.0, 1) as p90_hours
from measurable
where status_to > started_at
group by status
order by finished_periods desc;

-- Q3b. Requests that went backwards: Closed, then any other status.

with transitions as (
    select
        unique_key,
        lag(status) over (partition by unique_key order by status_from) as previous_status,
        status,
        status_from
    from main.fct_request_status_interval
)

select unique_key, previous_status, status as reopened_to, status_from as reopened_at
from transitions
where previous_status = 'Closed'
order by reopened_at;
