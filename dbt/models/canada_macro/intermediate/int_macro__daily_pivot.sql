-- Business-daily series side by side; the policy rate is carried forward to every date.
with obs as (
    select * from {{ ref('stg_valet__observations') }}
),

dates as (
    select distinct obs_date
    from obs
    where series_id in ('FXUSDCAD', 'FXEURCAD', 'BD.CDN.2YR.DQ.YLD', 'BD.CDN.10YR.DQ.YLD', 'V39079')
),

pivoted as (
    select
        d.obs_date,
        max(o.value) filter (where o.series_id = 'V39079') as policy_rate_raw,
        max(o.value) filter (where o.series_id = 'FXUSDCAD') as usdcad,
        max(o.value) filter (where o.series_id = 'FXEURCAD') as eurcad,
        max(o.value) filter (where o.series_id = 'BD.CDN.2YR.DQ.YLD') as yield_2y,
        max(o.value) filter (where o.series_id = 'BD.CDN.10YR.DQ.YLD') as yield_10y
    from dates as d
    left join obs as o on d.obs_date = o.obs_date
    group by d.obs_date
)

select
    obs_date,
    last_value(policy_rate_raw ignore nulls) over (
        order by obs_date rows between unbounded preceding and current row
    ) as policy_rate,
    usdcad,
    eurcad,
    yield_2y,
    yield_10y
from pivoted
