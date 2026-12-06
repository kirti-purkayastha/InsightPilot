-- Suspect ingredient x reaction term pairs per year since 2015. Pairs seen in fewer than
-- 10 reports in a year are dropped: it keeps the table small and avoids over-reading a
-- handful of reports.
select
    year(f.received_date) as report_year,
    s.active_ingredient,
    t.preferred_term,
    t.system_organ_class,
    count(*) as n_reports
from {{ ref('int_cv__report_suspect_ingredients') }} as s
inner join {{ ref('int_cv__report_reaction_terms') }} as t on s.report_id = t.report_id
inner join {{ ref('fct_adverse_reports') }} as f on s.report_id = f.report_id
where f.received_date >= date '2015-01-01'
group by all
having count(*) >= 10
