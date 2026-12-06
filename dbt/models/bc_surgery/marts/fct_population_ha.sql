-- BC Stats population on July 1 by health authority (and British Columbia).
select health_authority, year, population, population_type
from {{ ref('stg_bcstats__ha_population') }}
