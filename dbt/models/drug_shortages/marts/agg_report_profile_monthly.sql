-- Report-attribute cube: lets the app and the assistant slice reports without shipping the
-- report-level fact table.
select
    received_month as month,
    report_type,
    report_source,
    reporter_type,
    gender,
    age_group,
    outcome,
    count(*) as n_reports,
    count(*) filter (where is_serious) as n_serious,
    count(*) filter (where is_fatal) as n_fatal,
    count(*) filter (where is_hospitalization) as n_hospitalization
from {{ ref('fct_adverse_reports') }}
group by all
