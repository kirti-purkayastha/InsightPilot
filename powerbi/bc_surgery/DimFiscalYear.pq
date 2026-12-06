// DimFiscalYear: fiscal years (April to March). Relate [fiscal_year] to the same column in
// agg_ha_quarterly, agg_ha_annual, agg_procedure_annual and agg_ha_procedure_quarterly.
// Sort [fiscal_year] by [fy_start_year] (Column tools > Sort by column).
let
    Source = Table.Distinct(Table.SelectColumns(agg_ha_annual, {"fiscal_year", "fy_start_year"})),
    Interim = Table.Distinct(Table.SelectColumns(
        Table.SelectRows(agg_ha_quarterly, each [is_interim]), {"fiscal_year"})),
    InterimYears = Table.AddColumn(Interim, "fy_start_year",
        each Number.FromText(Text.Start([fiscal_year], 4)), Int64.Type),
    All = Table.Distinct(Table.Combine({Source, InterimYears}), {"fiscal_year"})
in
    All
