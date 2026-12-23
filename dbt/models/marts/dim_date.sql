-- One row per calendar day, from the oldest request in the warehouse to the last fully captured day.
-- Join on date_day for month/weekday labels (Q1 groups by month, the backlog by snapshot day).

with bounds as (
    select
        cast(min(created_date) as date) as first_day,
        max(_logical_date) as last_day
    from {{ ref('int_311__history') }}
)

select
    cast(day as date) as date_day,
    year(day) as year,
    month(day) as month,
    strftime(day, '%Y-%m') as year_month,
    isodow(day) as iso_weekday,
    dayname(day) as weekday_name,
    isodow(day) in (6, 7) as is_weekend
from bounds, unnest(range(cast(first_day as timestamp), cast(last_day as timestamp), interval 1 day)) as t(day)
