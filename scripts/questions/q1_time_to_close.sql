-- Q1. Time to close per agency x complaint type x borough x month (median, p90), in hours.
-- Run: duckdb -readonly data/warehouse.duckdb -f scripts/questions/q1_time_to_close.sql
-- Closed requests created since 2025-01-01 only: the baseline holds closed requests from then on
-- (ADR-0001), so older months would be missing most of their closed requests.
-- Excluded on purpose (staging flags): closed before created, closed without a date.

select
    strftime(created_date, '%Y-%m') as created_month,
    agency,
    complaint_type,
    borough,
    count(*) as closed_requests,
    round(median(date_diff('minute', created_date, closed_date)) / 60.0, 1) as median_hours,
    round(quantile_cont(date_diff('minute', created_date, closed_date), 0.9) / 60.0, 1) as p90_hours
from main.fct_service_request
where status = 'Closed'
  and created_date >= timestamp '2025-01-01'
  and not is_closed_before_created
  and not is_closed_without_date
group by all
having count(*) >= 100              -- too few requests make a median meaningless
order by closed_requests desc
limit 20;
