select
    extract_name,
    extract_date,
    source_url
from {{ source('drug_shortages_raw', 'cv_extract_meta') }}
