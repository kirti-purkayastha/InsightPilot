-- Shortage/discontinuation reports in the canonical schema; dates parsed leniently.
with src as (
    select * from {{ source('drug_shortages_raw', 'hps_reports') }}
)

select
    report_id,
    case
        when lower(report_type) like '%discontinu%' then 'Discontinuation'
        when lower(report_type) like '%shortage%' then 'Shortage'
        else coalesce(report_type, 'Unknown')
    end as report_type,
    coalesce(status, 'Unknown') as status,
    brand_name,
    common_name,
    company_name,
    din,
    atc_code,
    dosage_form,
    reason,
    try_cast(anticipated_start_date as date) as anticipated_start_date,
    try_cast(actual_start_date as date) as actual_start_date,
    try_cast(estimated_end_date as date) as estimated_end_date,
    try_cast(actual_end_date as date) as actual_end_date,
    try_cast(updated_date as timestamp) as updated_at,
    lower(coalesce(tier_3, '')) in ('true', '1', 'yes', 'y') as is_tier_3
from src
where report_id is not null
