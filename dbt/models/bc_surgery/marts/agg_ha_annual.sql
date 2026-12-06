-- Official annual totals per health authority, linked to the July 1 population of the year
-- the fiscal year starts in (fiscal 2025/26 runs April 2025 to March 2026, so July 2025).
-- Per-resident rates are only computed for the five regional health authorities and BC:
-- PHSA runs provincial services and has no population of its own.
with ann as (
    select * from {{ ref('stg_swt__annual') }}
    where is_all_facilities and is_all_procedures
)
select
    a.fiscal_year,
    a.fy_start_year,
    a.health_authority,
    a.cases_completed,
    a.cases_waiting as cases_waiting_year_end,
    a.median_wait_weeks,
    a.p90_wait_weeks,
    p.population,
    p.population_type,
    round(a.cases_completed * 100000.0 / p.population, 1) as completed_per_100k,
    round(a.cases_waiting * 100000.0 / p.population, 1) as waiting_per_100k
from ann as a
left join {{ ref('fct_population_ha') }} as p
    on p.health_authority = a.health_authority and p.year = a.fy_start_year
