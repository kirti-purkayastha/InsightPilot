{#
  Shared parsing for the BC Surgical Wait Times sheets (historical quarterly, interim quarterly,
  annual). Counts published as "<5" become NULL with a *_suppressed flag; nothing is imputed.
  The provincial total row "All Health Authorities" is renamed "British Columbia" so it joins
  to the BC Stats population table.
#}
{% macro swt_staging(source_table, has_quarter=true) %}
with src as (
    select * from {{ source('bc_surgery_raw', source_table) }}
),
parsed as (
    select
        trim(fiscal_year) as fiscal_year,
        cast(left(trim(fiscal_year), 4) as integer) as fy_start_year,
        {% if has_quarter %}
        upper(trim(quarter)) as fiscal_quarter,
        {% endif %}
        case trim(health_authority)
            when 'All Health Authorities' then 'British Columbia'
            else trim(health_authority)
        end as health_authority,
        trim(hospital_name) as hospital_name,
        trim(procedure_group) as procedure_group,
        try_cast(replace(waiting, ',', '') as bigint) as cases_waiting,
        trim(waiting) = '<5' as waiting_suppressed,
        try_cast(replace(completed, ',', '') as bigint) as cases_completed,
        trim(completed) = '<5' as completed_suppressed,
        cast(percentile_comp_50th as double) as median_wait_weeks,
        cast(percentile_comp_90th as double) as p90_wait_weeks,
        trim(hospital_name) = 'All Facilities' as is_all_facilities,
        trim(procedure_group) = 'All Procedures' as is_all_procedures,
        source_file
    from src
    where fiscal_year is not null
)
select
    *,
    {% if has_quarter %}
    case fiscal_quarter
        when 'Q1' then make_date(fy_start_year, 4, 1)
        when 'Q2' then make_date(fy_start_year, 7, 1)
        when 'Q3' then make_date(fy_start_year, 10, 1)
        when 'Q4' then make_date(fy_start_year + 1, 1, 1)
    end as quarter_start,
    fiscal_year || ' ' || fiscal_quarter as period_label
    {% else %}
    make_date(fy_start_year, 4, 1) as fiscal_year_start
    {% endif %}
from parsed
{% endmacro %}
