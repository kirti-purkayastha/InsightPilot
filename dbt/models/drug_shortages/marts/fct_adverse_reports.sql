with reactions as (
    select report_id, count(*) as n_reaction_terms
    from {{ ref('int_cv__report_reaction_terms') }}
    group by report_id
),

ingredients as (
    select report_id, count(*) as n_suspect_ingredients
    from {{ ref('int_cv__report_suspect_ingredients') }}
    group by report_id
)

select
    r.report_id,
    r.received_date,
    cast(date_trunc('month', r.received_date) as date) as received_month,
    r.report_type,
    r.report_source,
    r.reporter_type,
    r.gender,
    case
        when r.age_years is null then 'Unknown'
        when r.age_years < 18 then '0-17'
        when r.age_years < 45 then '18-44'
        when r.age_years < 65 then '45-64'
        else '65+'
    end as age_group,
    r.outcome,
    r.is_serious,
    (r.outcome = 'Fatal' or r.is_death) as is_fatal,
    r.is_hospitalization,
    r.is_life_threatening,
    coalesce(x.n_reaction_terms, 0) as n_reaction_terms,
    coalesce(i.n_suspect_ingredients, 0) as n_suspect_ingredients
from {{ ref('int_cv__reports_deduplicated') }} as r
left join reactions as x on r.report_id = x.report_id
left join ingredients as i on r.report_id = i.report_id
