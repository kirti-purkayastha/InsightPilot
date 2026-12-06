-- Suspect ingredient x reaction term pairs per year; pairs seen in fewer than 3 reports
-- in a year are dropped to keep the table small and avoid over-reading single reports.
select
    year(f.received_date) as report_year,
    s.active_ingredient,
    t.preferred_term,
    t.system_organ_class,
    count(*) as n_reports
from {{ ref('int_cv__report_suspect_ingredients') }} as s
inner join {{ ref('int_cv__report_reaction_terms') }} as t on s.report_id = t.report_id
inner join {{ ref('fct_adverse_reports') }} as f on s.report_id = f.report_id
group by all
having count(*) >= 3
