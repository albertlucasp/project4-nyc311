select 
    * exclude (_updated_at),
    _updated_at as valid_from,
    lead(_updated_at) over (partition by unique_key order by _run_id) as valid_to,
    (valid_to is null) as is_current
from {{ ref('int_311__changes') }}