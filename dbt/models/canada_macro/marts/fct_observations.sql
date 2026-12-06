-- Every observation of every series, with its label and unit (long format).
select
    o.series_id,
    s.label,
    s.series_group,
    s.unit,
    s.frequency,
    o.obs_date,
    o.value
from {{ ref('stg_valet__observations') }} as o
inner join {{ ref('stg_valet__series') }} as s on o.series_id = s.series_id
