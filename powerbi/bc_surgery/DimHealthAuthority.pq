// DimHealthAuthority: one row per health authority, plus British Columbia (the provincial
// total in the source files). Relate its [health_authority] to the same column in the agg_*
// and dq_* tables, to stat_spc[series_id] and to stat_rates[group_name].
let
    Source = Table.Distinct(Table.SelectColumns(agg_ha_annual, {"health_authority"})),
    Kind = Table.AddColumn(Source, "level", each
        if [health_authority] = "British Columbia" then "Province"
        else if [health_authority] = "Provincial Health Services Authority" then "Provincial authority"
        else "Regional health authority", type text),
    Order = Table.AddColumn(Kind, "sort_order", each
        if [level] = "Province" then 0 else if [level] = "Regional health authority" then 1 else 2,
        Int64.Type)
in
    Order
