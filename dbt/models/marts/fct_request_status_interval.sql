with flagged as (
    select
        unique_key, status, valid_from, valid_to, is_current,
        case when status is distinct from lag(status) over (partition by unique_key order by valid_from)
             then 1 else 0 end as is_new_status
    from {{ ref('int_311__history') }}
),

numbered as (
    select
        *,
        sum(is_new_status) over (partition by unique_key order by valid_from) as status_run
    from flagged
)

select
    unique_key,
    status,
    min(valid_from) as status_from,
    case when bool_or(is_current) then null else max(valid_to) end as status_to,
    count(*) as versions
from numbered
group by unique_key, status, status_run