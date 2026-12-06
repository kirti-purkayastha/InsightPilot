select
    cast(report_id as bigint) as report_id,
    record_type_eng as link_type
from {{ source('drug_shortages_raw', 'cv_report_links') }}
