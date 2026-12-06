-- One row per (report, canonical active ingredient) for products the reporter suspected.
select distinct
    rd.report_id,
    c.canonical_ingredient as active_ingredient
from {{ ref('stg_cv__report_drugs') }} as rd
inner join {{ ref('stg_cv__drug_ingredients') }} as i
    on rd.drug_product_id = i.drug_product_id
inner join {{ ref('int_cv__ingredient_canonical') }} as c
    on i.active_ingredient_id = c.active_ingredient_id
inner join {{ ref('int_cv__reports_deduplicated') }} as r
    on rd.report_id = r.report_id
where rd.drug_involvement in ('Suspect', 'Interacting')
