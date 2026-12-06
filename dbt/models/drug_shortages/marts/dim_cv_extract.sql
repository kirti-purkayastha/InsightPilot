select extract_name, extract_date, source_url
from {{ ref('stg_cv__extract') }}
