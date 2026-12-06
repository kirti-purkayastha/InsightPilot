# Domain pack: `drug_shortages`

Drug safety and shortages in Canada.

| Source | How it gets in | Status |
|---|---|---|
| Canada Vigilance Adverse Reaction Online Database (data extract) | Automatic: conditional download of the open.canada.ca ZIP | ✅ |
| Health Product Shortages Canada (formerly drugshortagescanada.ca) | Manual CSV drop **or** authenticated API from your own machine | ⚠️ optional |

## Adding shortage data

The shortage site requires a verified account, and it serves a Cloudflare bot challenge to cloud
runners (GitHub Actions, Streamlit Cloud). InsightPilot does not try to get around that. Use one
of these instead:

**Option A: manual export (simplest)**
1. Create and verify an account at <https://healthproductshortages.ca>.
2. Search for reports (leave the search box empty to get everything) and export the results to CSV.
3. Save the file(s) as `data/drug_shortages/raw/manual/<anything>.csv`.
4. Run `make ingest transform DOMAIN=drug_shortages` (or `make all`).

The ingestor maps columns by name onto a canonical schema (`report_id, report_type, status,
brand_name, company_name, din, atc_code, reason, start/end dates, tier_3`, …). Any column it
cannot map is logged as `unmapped shortage columns` so a format change is visible.

**Option B: API from your own machine**
```bash
export HPS_EMAIL=you@example.com HPS_PASSWORD='…'   # never commit these
uv run insightpilot ingest drug_shortages
```
This uses the documented endpoints (`POST /api/v1/login`, then `GET /api/v1/search` paged by
`orderby=id&order=asc`; limit 1,000 requests/hour).

Without either, the shortage tables are empty and the app shows a "no shortage data" notice.
**No shortage figures are ever made up.** The only shortage-shaped rows in the repo are
`tests/fixtures/SYNTHETIC_hps_shortages.csv`, which is labelled synthetic and used only by tests.

## Sample data

`sample/cv_extract_sample.zip` holds about 1% of real Canada Vigilance reports (`report_id % 100
== 7`) with their reactions, drugs, ingredients and links, in the original format. It was built
by `scripts/make_cv_sample.py`. `insightpilot ingest drug_shortages --sample` uses it, with no
network needed.

## Attribution & licence

Contains information from Health Canada's Canada Vigilance Adverse Reaction Online Database,
licensed under the [Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada).
Adverse reaction reports describe suspected associations and do not establish causality.

## Files

* `config.yaml`: KPIs, charts, forecast/anomaly targets, NL2SQL allowlist, brief layout
* `ingest.py`: `DrugShortagesIngestor`
* `docs/`: documents indexed for retrieval (with source URLs)
* `eval_questions.yaml`: golden NL2SQL questions
* dbt models: `dbt/models/drug_shortages/`
