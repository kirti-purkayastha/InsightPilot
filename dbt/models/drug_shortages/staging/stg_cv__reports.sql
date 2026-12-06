-- One row per adverse reaction report, typed and decoded.
-- Seriousness criteria flags use 1 = yes, 2 = no, blank = not recorded (older reports).
with extract as (
    select extract_date from {{ ref('stg_cv__extract') }}
),

src as (
    select * from {{ source('drug_shortages_raw', 'cv_reports') }}
),

typed as (
    select
        cast(src.report_id as bigint) as report_id,
        src.report_no,
        cast(src.version_no as integer) as version_no,
        {{ parse_two_digit_date('src.date_received', 'extract.extract_date') }} as received_date,
        {{ parse_two_digit_date('src.date_int_received', 'extract.extract_date') }} as initial_received_date,
        coalesce(src.report_type_eng, 'Unknown') as report_type,
        coalesce(src.gender_eng, 'Unknown') as gender,
        try_cast(src.age_y as double) as age_years,
        coalesce(src.outcome_eng, 'Unknown') as outcome,
        src.seriousness_eng = 'Serious' as is_serious,
        src.death = '1' as is_death,
        src.disability = '1' as is_disability,
        src.congenital_anomaly = '1' as is_congenital_anomaly,
        src.life_threatening = '1' as is_life_threatening,
        src.hosp_required = '1' as is_hospitalization,
        src.other_medically_imp_cond = '1' as is_other_medically_important,
        coalesce(src.reporter_type_eng, 'Not recorded') as reporter_type,
        coalesce(src.source_eng, 'Not recorded') as report_source
    from src
    cross join extract
)

select *
from typed
where received_date >= cast('{{ var("cv_min_date") }}' as date)
