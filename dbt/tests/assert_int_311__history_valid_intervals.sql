-- SCD2 rules for int_311__history. Returns the rows that break one; passes when it returns nothing.
-- 1. every ticket has exactly one current version
-- 2. every closed interval ends after it starts

select unique_key, 'not exactly one current version' as problem
from {{ ref('int_311__history') }}
group by unique_key
having count(*) filter (where is_current) <> 1

union all

select unique_key, 'valid_to is not after valid_from' as problem
from {{ ref('int_311__history') }}
where valid_to <= valid_from
