-- Total population (all ages, all genders) by health authority and year, July 1.
-- Region "British Columbia" is the province; estimates up to the latest year, then projections.
select
    trim(region_name) as health_authority,
    cast(year as integer) as year,
    trim(type) as population_type,
    cast(population as bigint) as population
from {{ source('bc_surgery_raw', 'ha_population') }}
where trim(gender) = 'T'
