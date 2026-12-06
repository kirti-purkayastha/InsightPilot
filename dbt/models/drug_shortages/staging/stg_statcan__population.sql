-- Canada population on July 1 by gender (Total / Male / Female) and report age group.
-- Statistics Canada publishes gender (Men+ / Women+); they are labelled Male / Female here to
-- match Canada Vigilance's sex field, as the closest available categories.
select
    cast(year as integer) as year,
    gender,
    age_group,
    sum(population) as population
from {{ source('drug_shortages_raw', 'statcan_population') }}
group by 1, 2, 3
