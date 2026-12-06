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

### D5. Publish app tables as Parquet; materialise a read-only DuckDB at startup
A DuckDB file of the drug marts was 11 MB; the same tables as zstd Parquet are ~1.5 MB. The
pipeline publishes `artifacts/<domain>/tables/*.parquet` plus a manifest. The app rebuilds
`data/<domain>/app.duckdb` when the manifest fingerprint changes (<1 s) and opens it with
`read_only=True`, `enable_external_access=false` and `lock_configuration=true`.
*Trade-off:* one extra start-up step; much smaller git history for scheduled refreshes.

### D6. Canonical active ingredients by identical product sets
The extract lists every synonym and code name per product ("infliximab", "infliximab, ca2 igg",
"chimeric a2 … antibody", …), so raw names multiplied counts up to 7×. Ingredient IDs that
appear on exactly the same set of products are merged and labelled with the oldest ID's name
(usually the INN). This reduced 22,387 IDs to 6,904 ingredients. Combination partners are not
merged: they also appear on single-ingredient products.
*Trade-off:* a synonym that appears on even one extra product stays separate; there is no
external vocabulary such as RxNorm, by design ($0, offline).

### D7. Anomaly noise scale that survives robust STL overfitting
Robust STL fits most points almost exactly, so the residual MAD underestimates noise. On a
synthetic series it flagged 9 of 60 points. The scale is the max of the residual MAD, the MAD of
seasonal differences ÷ √2, and 1% of the series level. Leading zeros are dropped and a
two-season burn-in applies. On real data the drug pack went from 334 flags to 71, and the
remaining ones match visible surges and reporting gaps.

### D8. Ties go to the simpler model; Naive added for macro
USD/CAD: AutoETS, AutoARIMA and Naive have identical backtest MAE. Picking "AutoARIMA" would
dress up a random walk as a model. Ties (6 significant digits) go to the simplest model.

### D9. Report-level fact stays in the warehouse
`fct_adverse_reports` (824k rows) is replaced in the app by `agg_report_profile_monthly`, a
112k-row cube with the same attributes. Every dashboard breakdown and assistant question that
counts reports still works; per-report lookups are deliberately unavailable in the app.

### D10. The SQL gate is an AST allowlist, and the database is read-only too
LLM SQL is parsed with sqlglot. It must be one statement and a query (SELECT/WITH/UNION).
Tables must be on the domain allowlist, with no schema or catalog prefixes. File, network,
settings and catalog functions are rejected. A row limit is added by wrapping the query.
Separately, the app database is opened `read_only` with external access disabled and the
configuration locked. Either layer alone would stop `DROP TABLE`. Together, a bypass needs
two independent failures. Queries run on a cursor that a timer interrupts after `timeout_s`.

### D11. Schema context is generated from dbt docs plus a data profile
The prompt's schema is built from `_schema_docs`, the column descriptions exported from dbt.
Each column also gets its real value list (low-cardinality text) or its range (dates). That
makes the model write `report_source = 'MAH'` rather than guess `'Manufacturer'`. Values are
sorted deterministically so identical questions give identical prompts, which keeps the
response cache and the recorded-eval hashes stable.

### D12. Evals score execution results, and the Claude baseline is recorded
Accuracy is result-set equivalence with hand-written gold SQL. Column names, column order and
extra columns are ignored. Row order is checked only for ranking/time-series questions.
Numbers match within a relative tolerance of 1e-4. As instructed, until free-tier keys are
added the models were tested with Claude. A fresh-context Claude Code sub-agent answered the
exact exported app prompts. It had no access to the gold SQL, the repo or the database. Its
replies are stored in `evals/recorded/` and scored by the same pipeline. The report labels
this "recorded responses" and does not present it as a free-tier result. Model identifiers
are deliberately not pinned in the repo. A gold-SQL "oracle" replay must score 100%, and
this is enforced in tests so the scorer itself is checked.

### D13. Retrieval is hybrid: embeddings plus a light lexical re-rank
MiniLM embeddings blur dates and section numbers. The seven 2026 rate announcements are
near-duplicates that differ mainly by date. So the top 50 vector candidates are re-ranked
by cosine + 0.3 × the share of question terms (numbers kept) found in the chunk's title,
heading or text. Macro hit@4 went from 80% to 100%; hit@1 is 60% (documented limitation).
Two golden retrieval labels were wrong (the expected page did not contain the answer). They
were corrected after checking the documents. The retriever was not tuned to those labels.

### D14. RAG without an LLM is extractive
With no key, document questions return the top passages with their citations rather than
an error. Answers from an LLM keep only the sources they actually cite.

### D15. Presentation logic lives in `src/`, Streamlit pages stay thin
KPI formatting, data queries, drill-down SQL and figures are in `insightpilot.ui` and are
unit-tested (99–100% coverage). The pages in `app/` only lay things out. A headless AppTest
renders every page for every domain in CI, in no-key mode.

### D16. The brief's numbers never come from the LLM
`brief.facts` computes every figure. The default summary is a deterministic template. The
optional AI summary receives only the fact sheet and is told to copy numbers exactly. If it
fails or returns no bullets, the template is used. The PDF labels which one it is.

### D17. Published artifacts are committed to git; the generated brief is not
Committed artifacts (~2 MB of Parquet per domain) mean a fresh clone runs the app at once, with
no downloads, object storage or secrets. The daily workflow commits only when the content changes. The RAG
index is rebuilt only when the corpus hash changes, and `brief.pdf` (re-dated daily) is
ignored, with samples kept in `assets/`. *Trade-off:* history grows with each data change.
Object storage is the production answer (roadmap).

### D18. The Docker image is app-only
The image installs runtime dependencies only (no dbt or statsforecast) and pre-fetches the
embedding model. It runs as a non-root user and gives ownership of only the directories it
writes. A recursive `chown` had doubled the image (6.1 → 2.2 GB). uv is installed from PyPI
rather than a registry image so the build works behind restrictive proxies. Rebuilding data in
Docker uses the separate `pipeline` compose profile.

### D19. No hosted demo
The project runs locally (`make app`) or in Docker; it is not hosted. A public app would have to
manage abuse of the LLM-backed features and cold starts, and its URL would need maintaining.
The README shows the app through a GIF, screenshots and two sample PDF briefs instead. The app
stays host-agnostic (it reads only the committed artifacts), so hosting can be added later
without code changes.

### D20. Statistics are computed in the pipeline and published as tables
SPC limits and signals, rates with confidence intervals, and rate tests are computed by
`insightpilot train` into `stat_spc`, `stat_rates` and `stat_rate_tests`. The app, the brief,
NL→SQL and the Power BI kit only read them. One tested implementation serves every surface, and
scipy stays out of the app image. *Trade-off:* changing a baseline means re-running `train`;
the app cannot recompute limits interactively.

### D21. XmR control charts with a fixed baseline and the standard healthcare rules
Each chart is an individuals (XmR) chart. The limits are the baseline mean ± 3σ, with σ the mean
moving range / 1.128. A count's lower limit is floored at 0. The baseline is configured per
chart (`baseline_start`, `baseline_points`), so new points are judged against a stated period
rather than against themselves. Earlier points are drawn but not tested. Signals use the rules
common in NHS and IHI practice (Provost & Murray):
* a point outside the limits;
* a shift of 8 or more points on one side of the centre;
* a trend of 6 or more points rising or falling;
* 2 of 3 points beyond 2σ on the same side;
* 15 or more points hugging the centre (within 1σ).

XmR fits monthly or quarterly aggregates without needing subgroup sizes. *Rejected:* p-charts
and u-charts, which need denominators per point that most series lack. They would also
overstate signals at these volumes, where overdispersion is large; that would need Laney
corrections.

### D22. Exact tests and Holm correction for rates; each group against the rest
Rate intervals are exact Poisson (Garwood). Two rates are compared with the conditional exact
test (binomial on the split of events), and the rate-ratio interval comes from Clopper–Pearson.
Each group is tested against the *rest* of the reference population, not against a total that
includes it, and against its own previous period. P-values are Holm-adjusted within each family
(comparison type × subset × period), because many groups are tested at once. *Rejected:* normal
approximations, which fail for small counts (rare procedures, small age groups).

### D23. BC rates are crude and by place of service, and say so
`completed_per_100k` divides surgeries performed in a health authority by its residents.
Age-standardisation would need procedure counts by patient age, which are not published, and
the data cannot follow patients who travel for surgery. PHSA has no resident population, so it
is left out, and the "British Columbia" reference in rate tests is the sum of the five regional
authorities, not the published provincial total. The caveat sits beside every rate in the app,
the brief and the Power BI guide.

### D24. BC surgical data: official totals, suppression kept, gap not filled
Counts below 5 are published as `<5`. They load as NULL with a flag, are never imputed, and
totals always come from the official all-facility rows. A reconciliation mart and dbt tests
watch two things:
* detail coverage, which must stay at or above 80%;
* agreement between the quarterly and annual files, within 1%.

The quarterly history stops at 2024/25 Q4 while the annual file includes 2025/26. Rather than
interpolate quarters, forecasts are trained on the continuous history and checked against the
2025/26 annual total. The result, a 0.03% error, is reported as a KPI.

### D25. Only openly licensed documents in the RAG corpus; Power BI as code
gov.bc.ca web pages are "all rights reserved", so the BC corpus uses only:
* the open.canada.ca dataset records (OGL-BC);
* the Canada Health Act.

The Power BI companion is plain-text Power Query and DAX, generated or checked against the
exported schemas by tests, rather than a binary `.pbix` that cannot be reviewed in git or built
on Linux. The guide recommends saving as `.pbip` for anyone who commits a report.
