-- Open backlog per agency per day, by age bucket (design question Q2).
-- Grain: one row per snapshot_date x agency x age_bucket.
--
-- "Open on day D" (Albert's rule B): the request is in any status except Closed or Cancel at the
-- END of day D, midnight New York time. One count per request per day (an end-of-day snapshot).
-- Days: the first nightly logical date up to the day before the last one, so every day is fully captured.
--
-- Before a request's first captured version the snapshots know nothing about it, so we fall back to
-- the city's own dates: open from created_date until closed_date (or until the first version, if that
-- comes first). Those requests are counted in open_inferred as well as open_requests.
--
-- Zombie policy: a request open for more than 365 days is a zombie. Zombies are counted, never dropped,
-- and land in the 'over 1 year' bucket with is_zombie = true, so a chart can show or hide them.

with history as (
    select
        unique_key,
        agency,
        status,
        created_date,
        created_date at time zone 'America/New_York' as created_at,
        closed_date at time zone 'America/New_York' as closed_at,
        valid_from,
        valid_to,
        _run_id,
        _logical_date
    from {{ ref('int_311__history') }}
),

days as (
    select
        cast(day as date) as snapshot_date,
        (day + interval 1 day) at time zone 'America/New_York' as day_end
    from (
        select unnest(range(
            cast(min(_logical_date) as timestamp),
            cast(max(_logical_date) as timestamp),
            interval 1 day
        )) as day
        from history
    )
),

first_versions as (
    select *
    from history
    qualify row_number() over (partition by unique_key order by _run_id) = 1
),

open_periods as (
    -- seen by our captures in an unfinished status
    select unique_key, agency, created_date, valid_from as open_from, valid_to as open_to, false as is_inferred
    from history
    where status not in ('Closed', 'Cancel')

    union all

    -- before the first captured version: trust created_date / closed_date
    select unique_key, agency, created_date, created_at, least(valid_from, closed_at), true
    from first_versions
    where created_at < least(valid_from, closed_at)
),

open_on_day as (
    select
        d.snapshot_date,
        p.agency,
        p.is_inferred,
        date_diff('day', cast(p.created_date as date), d.snapshot_date) as age_days
    from days as d
    inner join open_periods as p
        on p.open_from <= d.day_end
        and (p.open_to is null or p.open_to > d.day_end)
),

bucketed as (
    select
        snapshot_date,
        agency,
        is_inferred,
        case
            when age_days <= 7 then '0-7 days'
            when age_days <= 30 then '8-30 days'
            when age_days <= 90 then '31-90 days'
            when age_days <= 365 then '91-365 days'
            else 'over 1 year'
        end as age_bucket
    from open_on_day
)

select
    snapshot_date,
    agency,
    age_bucket,
    age_bucket = 'over 1 year' as is_zombie,
    count(*) as open_requests,
    count(*) filter (where is_inferred) as open_inferred
from bucketed
group by snapshot_date, agency, age_bucket
