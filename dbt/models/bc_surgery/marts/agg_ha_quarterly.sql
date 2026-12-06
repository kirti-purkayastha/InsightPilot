-- Official health authority totals per quarter (the published "All Facilities / All
-- Procedures" rows), including the provincial total as "British Columbia".
select
    quarter_start,
    fiscal_year,
    fiscal_quarter,
    period_label,
    health_authority,
    cases_waiting,
    cases_completed,
    median_wait_weeks,
    p90_wait_weeks,
    is_interim
from {{ ref('int_swt__quarterly_combined') }}
where is_all_facilities and is_all_procedures
