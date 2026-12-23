-- How many rows the publisher re-writes per day vs how many really change (design question Q4).
-- Grain: one row per publisher_day (the UTC date of :updated_at), fully captured days only
-- (same range as fct_daily_backlog).
--
-- rows_rewritten  = distinct (ticket, :updated_at) pairs we captured for that day
-- rows_changed    = new versions of a ticket we had already seen (its row_hash differs)
-- rows_first_seen = the first capture of a ticket: nothing earlier to compare with
-- rows_unchanged  = re-written with nothing changed (the rest)

with days as (
    select cast(unnest(range(
        cast(min(_logical_date) as timestamp),
        cast(max(_logical_date) as timestamp),
        interval 1 day
    )) as date) as publisher_day
    from {{ ref('int_311__history') }}
),

rewrites as (
    select publisher_day, count(*) as rows_rewritten
    from (
        select distinct unique_key, _updated_at, cast(_updated_at at time zone 'UTC' as date) as publisher_day
        from {{ ref('stg_311__requests') }}
    )
    group by publisher_day
),

versions as (
    select
        cast(valid_from at time zone 'UTC' as date) as publisher_day,
        row_number() over (partition by unique_key order by _run_id) = 1 as is_first
    from {{ ref('int_311__history') }}
),

version_counts as (
    select
        publisher_day,
        count(*) filter (where not is_first) as rows_changed,
        count(*) filter (where is_first) as rows_first_seen
    from versions
    group by publisher_day
)

select
    d.publisher_day,
    coalesce(r.rows_rewritten, 0) as rows_rewritten,
    coalesce(v.rows_changed, 0) as rows_changed,
    coalesce(v.rows_first_seen, 0) as rows_first_seen,
    coalesce(r.rows_rewritten, 0) - coalesce(v.rows_changed, 0) - coalesce(v.rows_first_seen, 0) as rows_unchanged,
    round(100.0 * coalesce(v.rows_changed, 0) / nullif(r.rows_rewritten, 0), 2) as pct_changed
from days as d
left join rewrites as r using (publisher_day)
left join version_counts as v using (publisher_day)
