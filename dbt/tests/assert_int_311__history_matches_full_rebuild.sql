-- Saturday 4 exit check: the incremental history must equal a full rebuild from int_311__changes.
-- Compares the key, the content fingerprint and the interval of every version.
-- Returns every row that differs, labelled with the side it is on; passes when it returns nothing.

with full_rebuild as (
    select
        unique_key,
        _run_id,
        row_hash,
        _updated_at as valid_from,
        lead(_updated_at) over (partition by unique_key order by _run_id) as valid_to
    from {{ ref('int_311__changes') }}
),

incremental as (
    select unique_key, _run_id, row_hash, valid_from, valid_to
    from {{ ref('int_311__history') }}
)

select 'only in incremental' as side, *
from (select * from incremental except all select * from full_rebuild)

union all

select 'only in full rebuild' as side, *
from (select * from full_rebuild except all select * from incremental)
