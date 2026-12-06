# Data card

Every source below was checked from the build environment on **2026-12-06** before any ingest
code was written. Schemas here come from real responses and files, not from memory.

## Summary

| Domain pack | Source | Access | Licence | Upstream refresh | Status |
|---|---|---|---|---|---|
| `drug_shortages` | Canada Vigilance Adverse Reaction Online Database (data extract) | Public ZIP, no key | Open Government Licence – Canada | Quarterly (open.canada.ca says `P3M`) | ✅ Automated |
| `drug_shortages` | Health Canada Drug Product Database (DPD) API | Public JSON API, no key | Open Government Licence – Canada | Nightly | ✅ Automated (enrichment) |
| `drug_shortages` | Health Product Shortages Canada (formerly drugshortagescanada.ca) | Needs a verified account; site is behind a Cloudflare bot challenge | Site terms of use | Continuous | ⚠️ Manual drop (`data/raw/drug_shortages/`) |
| `canada_macro` | Bank of Canada Valet API | Public JSON API, no key | Bank of Canada Terms of Use (reuse with attribution) | Business daily / monthly | ✅ Automated |

## 1. Canada Vigilance Adverse Reaction Online Database

* **Landing page:** <https://open.canada.ca/data/en/dataset/9cbaef00-b52c-4a70-9fed-d9aa8263ab74>
* **Download:** `https://open.canada.ca/data/dataset/9cbaef00-b52c-4a70-9fed-d9aa8263ab74/resource/2e736909-ef1f-4d60-bfb6-f15b3be3b1fa/download/extract_extrait.zip`
  (302 redirect to `opencanada.blob.core.windows.net`)
* **Size:** 313,578,432 bytes zipped; about 2.5 GB unzipped.
* **Snapshot verified:** folder `cvponline_extract_20241130/`. **The newest report is dated 2024-11-30**,
  and the resource was last modified 2025-05-28. Upstream publishes this extract with a long lag.
  The dashboards say so instead of implying the data is current.
* **Format:** ASCII/UTF-8 text with no header row. Fields are wrapped in `"` and separated by `$`
  (so each separator appears as `"$"`). English/French pairs sit side by side.
* **Licence:** Open Government Licence – Canada. A small sample of real rows ships in
  `tests/fixtures/` with attribution.

### Files used

| File | Columns | Rows (2024-11-30 extract) | Used for |
|---|---|---|---|
| `reports.txt` | 42 | 1,154,017 | One row per adverse reaction report (AER) |
| `reactions.txt` | 10 | ~3.6M | MedDRA preferred term + system organ class per report |
| `report_drug.txt` | 22 | ~4.5M | Products on each report (suspect / concomitant) |
| `drug_product_ingredients.txt` | 5 | ~350k | Product → active ingredient |
| `report_links.txt` | 5 | ~0.6M | Duplicate / linked reports |
| `*_lx.txt` | 4 | small | Lookups (gender, outcome, seriousness, source, report type) |

`literature_reference.txt` and `report_drug_indication.txt` are skipped in v1 to keep the build
small.

### Column mapping (verified)

The column order of `reports.txt` was checked by matching raw rows against the named-field JSON
API (`https://health-products.canada.ca/api/canada-vigilance/report/?id=…`) for report IDs `3`
and `907701779`:

```
report_id, report_no, version_no, date_received, date_int_received, mah_no,
report_type_code, report_type_eng, report_type_fr, gender_code, gender_eng, gender_fr,
age, age_y, age_unit_eng, age_unit_fr, outcome_code, outcome_eng, outcome_fr,
weight, weight_unit_eng, weight_unit_fr, height, height_unit_eng, height_unit_fr,
seriousness_code, seriousness_eng, seriousness_fr, death, disability, congenital_anomaly,
life_threatening, hosp_required, other_medically_imp_cond, reporter_type_eng, reporter_type_fr,
source_code, source_eng, source_fr, e2b_imp_safetyreport_id, authority_numb, company_numb
```

`reactions.txt`: `reaction_id, report_id, duration, duration_unit_eng, duration_unit_fr,
pt_name_eng, pt_name_fr, soc_name_eng, soc_name_fr, meddra_version`

`drug_product_ingredients.txt`: `drug_product_ingredient_id, drug_product_id, drug_name,
active_ingredient_id, active_ingredient_name`

`report_drug.txt` (first six used): `report_drug_id, report_id, drug_product_id, drug_name,
drug_involvement_eng, drug_involvement_fr, …` (route, dose, frequency, therapy duration,
dosage form)

### Data quality notes (found during profiling)

1. **Two-digit years.** Dates look like `05-JUN-73`. Python's `%y` maps `65`–`68` to
   2065–2068, so about 13k reports would land in the future. The ingestor pivots against the
   extract date: any year after the extract year moves back 100 years.
2. **Seriousness flags** (`death`, `hosp_required`, …) are `1` = Yes, `2` = No, and blank for
   older reports. Confirmed against the API's labelled output.
3. **Reporting artefacts.** Volume rose from ~3.3k reports/month (2015) to ~7.5k (2024). That
   is driven by reporting practice (MAH submissions, E2B electronic reporting), not only by
   safety signals. Counts are *reports*, not incidence.
4. **Duplicates.** `report_links.txt` flags duplicate reports. The marts drop reports flagged as
   duplicates of another report.
5. **No causality.** A report means someone suspected an association. It does not prove the
   drug caused the reaction. This disclaimer appears in the app, the brief and the assistant's
   answers.

## 2. Health Canada Drug Product Database (DPD) API

* **Base:** `https://health-products.canada.ca/api/drug/`. Verified endpoints:
  `drugproduct/?din=02242705` → `{drug_code, class_name, drug_identification_number,
  brand_name, descriptor, number_of_ais, ai_group_no, company_name, last_update_date}`;
  `therapeuticclass/?id=2049` → `{drug_code, tc_atc_number, tc_atc}`.
* **Use:** optional DIN → ATC class enrichment for shortage reports.

## 3. Health Product Shortages Canada ⚠️ blocked for automation

* The site moved from `drugshortagescanada.ca` to **`healthproductshortages.ca`**.
* **API** (documented at `healthproductshortages.ca/blog/52`, 2026-04-15): base
  `https://healthproductshortages.ca/api/v1`, `POST login` with the email/password of a
  **verified web account**. That returns an `auth-token` header used for `GET search`
  (paginated: `total, limit, offset, page, remaining, data, total_pages`; filters
  `filter_status ∈ {resolved, anticipated_shortage, active_confirmed, avoided_shortage,
  discontinued}`, `orderby ∈ {id, company_name, brand_name, status, type, updated_date}`),
  `GET shortages/{id}`, and `GET discontinuances/{id}`. Rate limit: 1,000 requests/hour.
* **Blocker:** from this cloud environment every request gets a Cloudflare
  *"Just a moment…"* JavaScript challenge (HTTP 403). The project does not try to get around
  it.
* **What InsightPilot does:** the ingestor supports (a) a **manual CSV drop** in
  `data/raw/drug_shortages/` and (b) the authenticated API, using `HPS_EMAIL` / `HPS_PASSWORD`
  from the environment (never committed). This only works from a network Cloudflare lets
  through, such as a home machine. If neither is present, the shortage tables are empty and
  the app says so. **No shortage numbers are invented.** Unit tests use a fixture marked
  `SYNTHETIC` in its file name and header.

## 4. Bank of Canada Valet API

* **Base:** `https://www.bankofcanada.ca/valet/`. JSON; `observations/{series,…}/json`,
  `observations/group/{group}/json`, `groups/{group}/json`. Parameters: `start_date`,
  `end_date`, `recent`.
* **Response:** `{terms, seriesDetail{id:{label, description, dimension, metadata{unit,
  frequency}}}, observations[{d: date, <series>: {v: "string value"}}]}`. Values are strings
  and can be missing for some dates.
* **Licence:** Bank of Canada Terms of Use. Reuse is allowed with attribution and without
  implying endorsement. The terms ban circumventing request limits, so the ingestor makes one
  request per series group per run.
* **Series used (all verified):**

| Series | Label | Frequency | Unit |
|---|---|---|---|
| `V39079` | Target for the overnight rate | Business daily (from 2009-04-21) | % |
| `FXUSDCAD` | USD/CAD | Business daily | CAD per USD |
| `FXEURCAD` | EUR/CAD | Business daily | CAD per EUR |
| `BD.CDN.2YR.DQ.YLD` | Benchmark bond yield, 2-year | Business daily | % |
| `BD.CDN.10YR.DQ.YLD` | Benchmark bond yield, 10-year | Business daily | % |
| `V41690973` | Total CPI | Monthly | Index 2002=100 |
| `STATIC_TOTALCPICHANGE` | Total CPI, % change y/y | Monthly | % |
| `CPI_TRIM`, `CPI_MEDIAN`, `CPI_COMMON` | Core inflation measures | Monthly | % |

## 5. Analytics plan

### `drug_shortages` (pharmacovigilance + shortages)

**KPIs**

1. Adverse reaction reports received, latest full month (and change vs. the same month a year
   earlier)
2. Share of reports classed as serious (%)
3. Reports with a fatal outcome or death flag, latest full month
4. Top 10 suspect active ingredients by reports, trailing 12 months
5. Top system organ classes (MedDRA SOC), trailing 12 months
6. Reporter mix: market authorization holder vs. health professional vs. consumer
7. *(when shortage data is loaded)* Active shortages; new shortage reports in the last 30 days
8. *(when shortage data is loaded)* Median shortage duration; discontinuations share

**Forecast targets** (monthly, seasonal period 12, horizon 6)

1. Total adverse reaction reports per month
2. Serious adverse reaction reports per month
3. Reports in the largest system organ class, *General disorders and administration site
   conditions*

**Anomaly targets:** monthly reports per top-20 active ingredient (spike detection)

### `canada_macro`

**KPIs**

1. Policy (overnight target) rate and the date of its last change
2. Total CPI inflation y/y, latest month
3. Core inflation: CPI-trim and CPI-median, latest month
4. USD/CAD: latest, 30-day change, 30-day realised volatility
5. EUR/CAD: latest and 30-day change
6. 10y–2y yield-curve spread (bp)
7. Real policy rate (policy rate − CPI y/y)

**Forecast targets** (monthly averages, seasonal period 12, horizon 6)

1. Total CPI y/y (%)
2. CPI-trim (%)
3. USD/CAD monthly average. FX is close to a random walk, so the naive baseline is expected
   to be hard to beat. That is a deliberate, honest test.

**Anomaly targets:** daily USD/CAD and EUR/CAD log returns (shock days)
