-- Grain: one row per ticket (unique_key), holding its latest version.
-- A table, not a view (see dbt_project.yml): refreshed only by `dbt build`.

select *
from {{ ref('int_311__changes') }}
qualify row_number() over (
    partition by unique_key
    order by _run_id desc
) = 1