select
    series_id,
    label,
    description,
    unit,
    frequency,
    series_group
from {{ source('canada_macro_raw', 'valet_series') }}
