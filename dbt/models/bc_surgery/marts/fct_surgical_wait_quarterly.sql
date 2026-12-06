-- Finest grain: one hospital, one procedure group, one quarter. Total rows ("All Facilities",
-- "All Procedures") are excluded so sums do not double count. Suppressed cells (<5) are NULL,
-- so sums of this table are a lower bound (see dq_quarterly_reconciliation).
select
    quarter_start,
    fiscal_year,
    fiscal_quarter,
    period_label,
    health_authority,
    hospital_name,
    procedure_group,
    cases_waiting,
    cases_completed,
    median_wait_weeks,
    p90_wait_weeks,
    waiting_suppressed,
    completed_suppressed,
    is_interim
from {{ ref('int_swt__quarterly_combined') }}
where not is_all_facilities
  and not is_all_procedures
  and health_authority <> 'British Columbia'
