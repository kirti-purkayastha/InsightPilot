-- Guards the two-digit-year pivot: no report can be received after the extract date.
select f.report_id, f.received_date, e.extract_date
from {{ ref('fct_adverse_reports') }} as f
cross join {{ ref('dim_cv_extract') }} as e
where f.received_date > e.extract_date
