-- One row per agency code, with its full name (latest seen). Built from every version, not just the
-- current one, so an agency that only appears before a reassignment still has a row.
-- complaint_type and location have no extra attributes in the source, so they stay as plain
-- columns on the facts (degenerate dimensions) instead of getting their own dim tables.

select
    agency,
    arg_max(agency_name, _run_id) as agency_name
from {{ ref('int_311__history') }}
group by agency
