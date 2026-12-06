select
    cast(date_trunc('month', start_date) as date) as month,
    report_type,
    count(*) as n_new_reports,
    count(*) filter (where is_tier_3) as n_tier_3
from {{ ref('fct_shortage_reports') }}
where start_date is not null
group by all
