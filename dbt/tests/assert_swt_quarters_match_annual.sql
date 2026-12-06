-- The four published quarters of a fiscal year should add up to the annual file's total for
-- each health authority. The publisher restates data, so allow a 1% difference.
with q as (
    select fiscal_year, health_authority, sum(cases_completed) as q_completed, count(*) as n
    from {{ ref('agg_ha_quarterly') }}
    where not is_interim
    group by 1, 2
)
select q.fiscal_year, q.health_authority, q.q_completed, a.cases_completed
from q
join {{ ref('agg_ha_annual') }} as a using (fiscal_year, health_authority)
where q.n = 4
  and abs(q.q_completed - a.cases_completed) > 0.01 * a.cases_completed
