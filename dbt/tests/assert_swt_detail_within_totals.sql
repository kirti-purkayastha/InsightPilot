-- Suppression can only hide cases: the detail must never exceed the official total, and it
-- should cover at least 80% of it (the lowest observed coverage is ~83%, in Northern).
select *
from {{ ref('dq_quarterly_reconciliation') }}
where detail_completed > official_completed
   or completed_coverage_pct < 80
