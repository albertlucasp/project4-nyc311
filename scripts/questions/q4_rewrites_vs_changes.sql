-- Q4. How many rows the portal re-writes vs really changes, per day.
-- Run: duckdb -readonly data/warehouse.duckdb -f scripts/questions/q4_rewrites_vs_changes.sql
-- Dec 4 is the first capture (all first_seen). Dec 5-11 changes are dated to later re-writes
-- because the week-1 runs captured those days late; read the trend from Dec 13 on.

select * from main.mon_publisher_rewrites order by publisher_day;
