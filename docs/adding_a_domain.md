# Adding a domain

A domain is a folder. Nothing in `src/` changes. The two shipped packs are working examples:
`domains/canada_macro` (an API, about 90 lines of ingest) and `domains/drug_shortages` (a large
ZIP of `$`-delimited files, an optional credentialed API and a manual-drop fallback).

## Checklist (≈ 1 day)

| Step | Time | What |
|---|---|---|
| 1 | 1 h | **Verify the source.** Licence, update cadence, access (open? key? registration?) and schema. Write it in `docs/data_card.md`. If it needs registration, support a manual drop in `data/<d>/raw/manual/`. |
| 2 | 1 h | **Ingest**: `domains/<d>/ingest.py` with one `BaseIngestor` subclass. `fetch_live()` downloads (use `insightpilot.ingest.http` for retries and ETag caching), and `fetch_sample()` reads a small *real* sample committed in `domains/<d>/sample/`. Each writes tables with `self.write_table(name, arrow_table, source=url)`. |
| 3 | 2–3 h | **dbt**: `dbt/models/<d>/{staging,intermediate,marts}`. Sources read `{{ env_var('INSIGHTPILOT_RAW') }}/<table>.parquet`. Tag models with the domain and set `dbt_selector` in the config. Document every mart column, because the docs become the LLM's schema context. Add tests. |
| 4 | 1–2 h | **config.yaml**: title, description, disclaimer, attribution, `data_as_of_sql`, KPIs (SQL returning `value`, optional `delta`/`as_of`), charts, `explore`, `forecasting` targets (`ds`, `y`), `anomalies` targets (`series_id`, `ds`, `y`), `nl2sql` allow-list, guidance and 2–3 examples, `rag.sources`, `brief`, `suggested_questions`. Validation is strict (pydantic, `extra=forbid`). |
| 5 | 30 min | **Documents**: list public pages under `rag.sources` and run `insightpilot fetch-docs <d>`, or write Markdown with front matter (`title`, `source_url`, `publisher`, `retrieved`). Then `insightpilot index <d>`. |
| 6 | 1–2 h | **Evals**: `eval_questions.yaml` (≥25 questions with hand-written gold SQL; mark `ordered: true` where order matters) and `eval_rag.yaml` (question → expected doc ids). Check that every gold query runs. |
| 7 | 15 min | `insightpilot run-all <d>`, then `make app`. The domain appears in the switcher. Run `make test`: config, registry, export and eval-validity tests are parametrised over every pack. |

## Minimal skeleton

```python
# domains/my_domain/ingest.py
import pyarrow as pa
import pyarrow.parquet as pq

from insightpilot.ingest.base import BaseIngestor
from insightpilot.ingest.http import get_json


class MyDomainIngestor(BaseIngestor):
    """One ingestor per pack; the registry finds it automatically."""

    def fetch_live(self) -> None:
        url = self.params["api_url"]  # the `ingest:` block of config.yaml
        rows = get_json(self.client, url)["data"]
        self.write_table("observations", pa.Table.from_pylist(rows), source=url)

    def fetch_sample(self) -> None:
        path = self.sample_dir / "observations.parquet"
        self.write_table("observations", pq.read_table(path), source=str(path))
```

```yaml
# domains/my_domain/config.yaml (abridged)
name: my_domain
title: My Domain
tagline: One line for the sidebar.
ingest:
  api_url: https://example.org/api/observations
dbt_selector: path:models/my_domain
data_as_of_sql: select max(obs_date) as as_of from fct_observations
kpis:
  - id: latest
    label: Latest value
    format: float
    sql: select value from fct_observations order by obs_date desc limit 1
forecasting:
  - id: monthly_value
    label: Monthly value
    sql: select month as ds, avg_value as y from fct_monthly order by 1
nl2sql:
  tables: [fct_observations, fct_monthly, ml_forecasts, ml_anomalies]
```

## Rules of thumb

- **Never fabricate data.** If a source cannot be reached, the pipeline writes an empty table
  and the UI says why. Synthetic fixtures live only in `tests/fixtures/` and are labelled
  `SYNTHETIC`.
- **Keep the app tables small.** Export aggregates or cubes, not raw facts (see decision D9).
- **Write column docs as if for a new analyst.** The LLM reads exactly what you write.
