select
    received_month as month,
    count(*) as n_reports,
    count(*) filter (where is_serious) as n_serious,
    count(*) filter (where is_fatal) as n_fatal,
    count(*) filter (where is_hospitalization) as n_hospitalization,
    round(100.0 * count(*) filter (where is_serious) / count(*), 2) as pct_serious
from {{ ref('fct_adverse_reports') }}
group by received_month
