select
    cast(reaction_id as bigint) as reaction_id,
    cast(report_id as bigint) as report_id,
    pt_name_eng as preferred_term,
    coalesce(soc_name_eng, 'Not coded') as system_organ_class,
    meddra_version
from {{ source('drug_shortages_raw', 'cv_reactions') }}
