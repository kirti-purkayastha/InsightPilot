-- Reports per suspect active ingredient per month.
select
    f.received_month as month,
    s.active_ingredient,
    count(*) as n_reports,
    count(*) filter (where f.is_serious) as n_serious,
    count(*) filter (where f.is_fatal) as n_fatal
from {{ ref('int_cv__report_suspect_ingredients') }} as s
inner join {{ ref('fct_adverse_reports') }} as f on s.report_id = f.report_id
group by all
