select 
    * except (_updated_at),
    _updated_at as valid_from,
    lead(row_hash) over (partition by unique_key order by _run_id) as valid_to,
    (valid_to is null) as is_current
from {{ ref('int_311__changes') }}