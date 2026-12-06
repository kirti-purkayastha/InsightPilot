-- Statistics Canada July 1 population for Canada by gender and report age group.
select year, gender, age_group, population
from {{ ref('stg_statcan__population') }}
