# Design decisions & trade-offs

Each entry: the decision, why, and what was given up. Newest entries at the bottom.

### D1. Canada Vigilance instead of waiting on shortage data for the default pack
The shortage site needs a verified account and sits behind a Cloudflare challenge that blocks
automated clients from cloud runners. The `drug_shortages` pack therefore runs on Canada
Vigilance adverse reaction data, which is open, large and real. Shortage data is an optional
second source (manual CSV drop or authenticated API from an allowed network).
*Trade-off:* the default dashboard leads with pharmacovigilance rather than shortages until
shortage data is loaded.

### D2. Use the full ZIP extract, not the Canada Vigilance JSON API
The JSON API has no date or paging filters: `report/` returns all ~1.15M reports in one
response. The ZIP is a single, cacheable, documented download.
*Trade-off:* 313 MB per refresh. The refresh job sends a conditional request and skips the
download when `Last-Modified` hasn't changed.

### D3. Two-digit-year pivot relative to the extract date
`%y` parsing puts 1965–1968 reports in 2065–2068. Any parsed year later than the extract year
moves back 100 years. Covered by a unit test on real sample rows.

### D4. Counts are reports, not incidence
Report volume follows reporting practice (MAH obligations, electronic E2B submission). The
forecasts model *reporting volume*. Every surface carries a no-causality disclaimer.
