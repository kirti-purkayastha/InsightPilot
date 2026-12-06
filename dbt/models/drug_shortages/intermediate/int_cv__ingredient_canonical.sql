-- The extract lists every synonym of an ingredient on each product ("infliximab",
-- "infliximab, ca2 igg", "chimeric a2 ... antibody", ...), so counting raw names multiplies
-- reports. Ingredients that appear on exactly the same set of products are treated as
-- synonyms and labelled with the name of the oldest (lowest) ingredient id, usually the INN.
-- Real combination partners (e.g. acetaminophen + codeine) are not merged: each also appears
-- on products without the other, so their product sets differ.
with ingredient_products as (
    select
        active_ingredient_id,
        any_value(active_ingredient) as active_ingredient,
        md5(string_agg(cast(drug_product_id as varchar), ',' order by drug_product_id))
            as product_set_signature
    from {{ ref('stg_cv__drug_ingredients') }}
    group by active_ingredient_id
),

canonical as (
    select
        product_set_signature,
        arg_min(active_ingredient, active_ingredient_id) as canonical_ingredient
    from ingredient_products
    group by product_set_signature
)

select
    ip.active_ingredient_id,
    ip.active_ingredient,
    c.canonical_ingredient
from ingredient_products as ip
inner join canonical as c on ip.product_set_signature = c.product_set_signature
