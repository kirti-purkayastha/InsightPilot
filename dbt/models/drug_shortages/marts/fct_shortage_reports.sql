select
    report_id,
    report_type,
    status,
    brand_name,
    common_name,
    company_name,
    din,
    atc_code,
    dosage_form,
    reason,
    coalesce(actual_start_date, anticipated_start_date) as start_date,
    coalesce(actual_end_date, estimated_end_date) as end_date,
    actual_end_date is not null as is_resolved,
    lower(status) like '%active%' or lower(status) like '%anticipated%' as is_active,
    date_diff('day', coalesce(actual_start_date, anticipated_start_date), actual_end_date)
        as duration_days,
    updated_at,
    is_tier_3
from {{ ref('stg_hps__reports') }}
