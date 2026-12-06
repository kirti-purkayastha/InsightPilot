-- Every regional health authority and BC must have a population for every fiscal year.
select fiscal_year, health_authority
from {{ ref('agg_ha_annual') }}
where health_authority <> 'Provincial Health Services Authority'
  and population is null
