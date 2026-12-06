select
    obs_date,
    policy_rate,
    usdcad,
    eurcad,
    yield_2y,
    yield_10y,
    round((yield_10y - yield_2y) * 100, 1) as spread_10y_2y_bp,
    ln(usdcad / lag(usdcad) over (order by obs_date)) as usdcad_log_return,
    ln(eurcad / lag(eurcad) over (order by obs_date)) as eurcad_log_return
from {{ ref('int_macro__daily_pivot') }}
where obs_date >= (select min(obs_date) from {{ ref('int_macro__daily_pivot') }} where policy_rate is not null)
