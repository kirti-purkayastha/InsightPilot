-- Official annual totals per health authority (and British Columbia) and procedure group,
-- with the population for per-resident rates (NULL for PHSA).
select
    a.fiscal_year,
    a.fy_start_year,
    a.health_authority,
    a.procedure_group,
    a.cases_completed,
    a.cases_waiting as cases_waiting_year_end,
    a.median_wait_weeks,
    a.p90_wait_weeks,
    a.completed_suppressed,
    a.waiting_suppressed,
    p.population
from {{ ref('stg_swt__annual') }} as a
left join {{ ref('fct_population_ha') }} as p
    on p.health_authority = a.health_authority and p.year = a.fy_start_year
where a.is_all_facilities and not a.is_all_procedures
