select distinct
    cast(drug_product_id as bigint) as drug_product_id,
    cast(active_ingredient_id as bigint) as active_ingredient_id,
    lower(trim(active_ingredient_name)) as active_ingredient
from {{ source('drug_shortages_raw', 'cv_drug_ingredients') }}
where active_ingredient_name is not null
