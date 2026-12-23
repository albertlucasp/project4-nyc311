-- Rules for mon_publisher_rewrites: changed + first_seen can never exceed what was re-written.
-- Returns the days that break it; passes when it returns nothing.

select publisher_day, rows_rewritten, rows_changed, rows_first_seen
from {{ ref('mon_publisher_rewrites') }}
where rows_unchanged < 0
