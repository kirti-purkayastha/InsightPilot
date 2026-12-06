-- Reports per complete calendar year by gender and age group, for per-capita rates.
-- The extract's own year is excluded unless the extract is dated December 31.
with extract as (select max(extract_date) as extract_date from {{ ref('dim_cv_extract') }})
select
    year(received_date) as year,
    gender,
    age_group,
    count(*) as n_reports,
    count(*) filter (where is_serious) as n_serious
from {{ ref('fct_adverse_reports') }}, extract
where make_date(year(received_date), 12, 31) <= extract.extract_date
group by all
