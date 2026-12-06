select
    cast(report_drug_id as bigint) as report_drug_id,
    cast(report_id as bigint) as report_id,
    cast(drug_product_id as bigint) as drug_product_id,
    drug_name,
    coalesce(drug_involvement_eng, 'Unknown') as drug_involvement,
    route_admin_eng as route_of_administration,
    dosage_form_eng as dosage_form
from {{ source('drug_shortages_raw', 'cv_report_drugs') }}
