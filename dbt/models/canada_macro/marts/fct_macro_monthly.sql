-- One row per month: inflation measures plus monthly averages of daily series.
with monthly_obs as (
    select
        cast(date_trunc('month', obs_date) as date) as month,
        max(value) filter (where series_id = 'V41690973') as cpi_index,
        max(value) filter (where series_id = 'STATIC_TOTALCPICHANGE') as cpi_yoy,
        max(value) filter (where series_id = 'CPI_TRIM') as cpi_trim,
        max(value) filter (where series_id = 'CPI_MEDIAN') as cpi_median,
        max(value) filter (where series_id = 'CPI_COMMON') as cpi_common
    from {{ ref('stg_valet__observations') }}
    where series_id in ('V41690973', 'STATIC_TOTALCPICHANGE', 'CPI_TRIM', 'CPI_MEDIAN', 'CPI_COMMON')
    group by 1
),

daily_avg as (
    select
        cast(date_trunc('month', obs_date) as date) as month,
        avg(policy_rate) as policy_rate_avg,
        avg(usdcad) as usdcad_avg,
        avg(eurcad) as eurcad_avg,
        avg(yield_2y) as yield_2y_avg,
        avg(yield_10y) as yield_10y_avg,
        count(usdcad) as n_fx_days
    from {{ ref('fct_rates_daily') }}
    group by 1
)

select
    coalesce(m.month, d.month) as month,
    m.cpi_index,
    m.cpi_yoy,
    m.cpi_trim,
    m.cpi_median,
    m.cpi_common,
    round(d.policy_rate_avg, 3) as policy_rate_avg,
    round(d.usdcad_avg, 5) as usdcad_avg,
    round(d.eurcad_avg, 5) as eurcad_avg,
    round(d.yield_2y_avg, 3) as yield_2y_avg,
    round(d.yield_10y_avg, 3) as yield_10y_avg,
    round(d.policy_rate_avg - m.cpi_yoy, 3) as real_policy_rate,
    d.n_fx_days
from monthly_obs as m
full outer join daily_avg as d on m.month = d.month
