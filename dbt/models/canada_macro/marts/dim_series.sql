select series_id, label, description, unit, frequency, series_group
from {{ ref('stg_valet__series') }}
