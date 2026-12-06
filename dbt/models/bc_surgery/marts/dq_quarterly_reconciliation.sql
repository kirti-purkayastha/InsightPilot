-- Data quality: how much of each official health authority total is visible in the
-- hospital-by-procedure detail. The gap is the suppressed (<5) cells, so detail sums
-- (e.g. on the Explore page) undercount by this much.
with detail as (
    select
        quarter_start,
        health_authority,
        sum(cases_completed) as detail_completed,
        sum(cases_waiting) as detail_waiting,
        count(*) filter (where completed_suppressed) as suppressed_completed_cells,
        count(*) as detail_cells
    from {{ ref('fct_surgical_wait_quarterly') }}
    group by 1, 2
)
select
    t.quarter_start,
    t.period_label,
    t.health_authority,
    t.cases_completed as official_completed,
    d.detail_completed,
    t.cases_completed - d.detail_completed as completed_gap,
    round(100.0 * d.detail_completed / nullif(t.cases_completed, 0), 2) as completed_coverage_pct,
    t.cases_waiting as official_waiting,
    d.detail_waiting,
    round(100.0 * d.detail_waiting / nullif(t.cases_waiting, 0), 2) as waiting_coverage_pct,
    d.suppressed_completed_cells,
    d.detail_cells
from {{ ref('agg_ha_quarterly') }} as t
join detail as d using (quarter_start, health_authority)
