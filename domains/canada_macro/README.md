# Domain pack: `canada_macro`

Canadian macro monitor built on the [Bank of Canada Valet API](https://www.bankofcanada.ca/valet/docs)
(public, no key).

Series: policy rate (`V39079`), USD/CAD and EUR/CAD (`FXUSDCAD`, `FXEURCAD`), 2- and 10-year GoC
benchmark yields, total CPI (index and y/y), and CPI-trim / CPI-median / CPI-common. The list
lives in `config.yaml` under `ingest.series`. Add a Valet series id there to ingest it.

* **Refresh:** one API call per run (Bank of Canada terms ask clients to respect request limits).
* **Sample:** `sample/valet_observations.json` is a recorded real Valet response (from 2015
  onwards) used by `insightpilot ingest canada_macro --sample` and by tests.
* **Attribution:** Source: Bank of Canada. Reproduced under the Bank of Canada Terms of Use;
  no endorsement implied. CPI series originate from Statistics Canada.
