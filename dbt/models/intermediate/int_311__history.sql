-- SCD2 history of every NYC 311 request, built incrementally (the CV of each ticket).
-- Grain: one row per version of a ticket (unique_key, _run_id), with the interval it was true.
-- valid_from = the portal's re-write time of the first capture showing this version
--              (the real change happened at or before it).
-- valid_to   = the next version's valid_from; NULL means "present" (the current version).
{{ config(materialized='incremental', unique_key=['unique_key', '_run_id'], incremental_strategy='merge') }}

with new_versions as (
    select * exclude (_updated_at), _updated_at as valid_from
    from {{ ref('int_311__changes') }}
    {% if is_incremental() %}
    where _run_id > (select max(_run_id) from {{ this }})
    {% endif %}
),

{% if is_incremental() %}
combined as (
    select * exclude (valid_to, is_current)
    from {{ this }}
    where is_current
      and unique_key in (select unique_key from new_versions)
    union all by name
    select * from new_versions
),
{% else %}
combined as (select * from new_versions),
{% endif %}

chained as (
    select *, lead(valid_from) over (partition by unique_key order by _run_id) as valid_to
    from combined
)

select *, (valid_to is null) as is_current from chained
