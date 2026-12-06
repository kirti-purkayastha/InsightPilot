select
    series_id,
    cast(obs_date as date) as obs_date,
    value
from {{ source('canada_macro_raw', 'valet_observations') }}
where value is not null
