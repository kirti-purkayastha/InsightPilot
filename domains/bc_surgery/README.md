# Domain pack: `bc_surgery`

Scheduled surgery in British Columbia: volumes, waitlists and wait times by health authority,
hospital and procedure group, with population rates, control charts and forecasts.

| Source | How it gets in | Licence |
|---|---|---|
| [BC Surgical Wait Times](https://catalogue.data.gov.bc.ca/dataset/bc-surgical-wait-times) (Ministry of Health): quarterly history, annual file, current-year interim quarter (XLSX) | CKAN API at `catalogue.data.gov.bc.ca`: the newest file of each kind is picked by `last_modified` | Open Government Licence – BC |
| [BC Sub-Provincial Population Estimates](https://catalogue.data.gov.bc.ca/dataset/bc-sub-provincial-population-estimates-and-projections) (BC Stats), health authority file (CSV) | CKAN API | Open Government Licence – BC |

No key or account is needed.

## What the data can and cannot say

* **Scheduled surgery only.** Unscheduled (emergency) cases are excluded at source.
* **Small cells are suppressed.** Counts below 5 are published as `<5`. They load as NULL
  with a `*_suppressed` flag and are never imputed. So hospital-by-procedure detail covers about
  90–98% of each health authority's official total (Northern is lowest, about 90%).
  `dq_quarterly_reconciliation` reports the coverage every quarter, and a dbt test fails below 80%.
  Totals therefore always come from the official "All Facilities" / "All Procedures" rows
  (`agg_ha_*`, `agg_procedure_annual`), never from summed detail.
* **A gap in the quarterly series.** The quarterly file ends at 2024/25 Q4 (Jan–Mar 2025).
  Fiscal 2025/26 is published only as an annual total, and 2026/27 Q1 as an interim quarter
  (`is_interim = true`). The models do not fill the gap:
  * forecasts are trained on the continuous history and predict 2025/26;
  * the brief's forecast check compares that forecast with the annual total;
  * control charts exclude the interim quarter.
* **Restated figures.** The four published quarters of a year differ from the annual file by
  about 0.2%, because the publisher restates data. A dbt test allows 1%.
* **Crude rates, by place of service.** The per-100,000 rates divide surgeries *performed* in a
  health authority by the people who *live* there. They are not age-standardised and do not
  follow patients who travel for surgery. The Provincial Health Services Authority has no
  resident population, so it is left out of the rate comparisons, and "British Columbia" there
  means the sum of the five regional authorities. The Statistics page says this next to every
  rate.
* **Not an official report.** This is an analytical illustration built from public aggregate
  data. Use the Ministry's own publications for decisions.

## Sample data

`sample/` holds real, unmodified subsets for offline builds (`insightpilot ingest bc_surgery
--sample`):

* every "All Facilities" row;
* Interior Health hospital-level detail from 2020/21;
* the full health authority population file.

## Documents (RAG)

`docs/` contains only openly licensed text:

* the Open Government Portal records for the two datasets (OGL-BC);
* the Canada Health Act (Justice Laws Website).

Pages on www2.gov.bc.ca are © Province of BC, all rights reserved, so they are linked to, not
copied.

## Attribution

Contains information licensed under the Open Government Licence – British Columbia: BC Surgical
Wait Times (Ministry of Health) and BC Sub-Provincial Population Estimates and Projections
(BC Stats).
