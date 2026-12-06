-- Official totals per health authority (and British Columbia) and procedure group per quarter.
select
    quarter_start,
    fiscal_year,
    fiscal_quarter,
    period_label,
    health_authority,
    procedure_group,
    cases_waiting,
    cases_completed,
    median_wait_weeks,
    p90_wait_weeks,
    waiting_suppressed,
    completed_suppressed,
    is_interim
from {{ ref('int_swt__quarterly_combined') }}
where is_all_facilities and not is_all_procedures
