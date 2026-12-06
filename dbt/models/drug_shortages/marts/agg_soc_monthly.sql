-- Reports per MedDRA system organ class per month (a report counts once per class).
select
    f.received_month as month,
    t.system_organ_class,
    count(distinct t.report_id) as n_reports,
    count(distinct t.report_id) filter (where f.is_serious) as n_serious
from {{ ref('int_cv__report_reaction_terms') }} as t
inner join {{ ref('fct_adverse_reports') }} as f on t.report_id = f.report_id
group by all
