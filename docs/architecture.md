# Architecture

InsightPilot splits **heavy, scheduled work** (pipeline) from a **thin, read-only app**. The
pipeline produces small, versioned artifacts. The app only reads those, which is what lets it
run on free hosting.

```mermaid
flowchart TB
  subgraph pack[domains/&lt;name&gt;/: everything domain-specific]
    CFG[config.yaml]
    INGPY[ingest.py]
    DOCSD[docs/*.md]
    EVQ[eval_*.yaml]
  end
  subgraph core[src/insightpilot: domain-agnostic]
    REG[core.registry<br/>discovers packs]
    ING[pipeline.ingest<br/>BaseIngestor → raw Parquet]
    TR[pipeline.transform<br/>dbt build in a subprocess]
    TRAIN[pipeline.train<br/>forecasting + anomalies]
    EXP[pipeline.export<br/>app tables + dbt docs]
    IDX[rag.index<br/>chunk → embed → LanceDB]
    BR[brief<br/>facts → HTML → PDF]
    N2S[nl2sql<br/>schema · gate · executor]
    LLM[llm<br/>LiteLLM fallback + cache]
  end
  CFG --> REG
  INGPY --> ING
  ING -->|data/&lt;d&gt;/raw/*.parquet| TR
  TR -->|data/&lt;d&gt;/warehouse.duckdb| TRAIN
  TRAIN -->|ml schema| EXP
  EXP -->|artifacts/&lt;d&gt;/tables/*.parquet + manifest.json| APP
  DOCSD --> IDX -->|artifacts/&lt;d&gt;/rag| APP
  APP[Streamlit app] --> N2S --> LLM
  APP --> BR
```

## Layers

| Layer | Where | Notes |
|---|---|---|
| Ingest | `domains/<d>/ingest.py` (one `BaseIngestor` subclass) | Live fetch with ETag caching, plus a `--sample` path that uses real data shipped in the pack. Writes Parquet and a manifest. |
| Transform | `dbt/models/<d>/` | staging → intermediate → marts, with `not_null`, `unique`, `accepted_values`, `relationships` and custom tests, and full column docs. dbt runs in a subprocess so it never holds the DuckDB file. |
| ML | `forecasting/`, `anomalies/` | statsforecast AutoETS / AutoARIMA / Naive vs SeasonalNaive with rolling-origin CV, and STL / robust-z anomalies. Results land in the `ml` schema. |
| Publish | `pipeline/export.py` | Copies the configured marts and ml tables plus `_schema_docs` (dbt descriptions) and `_meta` to zstd Parquet with sha256 in `manifest.json`. About 2 MB per domain. |
| App DB | `core/appdb.py` | Materialises `data/<d>/app.duckdb` from the Parquet when the manifest fingerprint changes. Opened `read_only`, with external access disabled and configuration locked. |
| Ask the data | `nl2sql/` | The schema context comes from dbt docs plus a value profile. The sqlglot gate requires one SELECT, allow-listed tables, no file or system functions and a row-limit wrapper. The executor runs on a cursor that a timer interrupts. One self-repair attempt. |
| Ask the docs | `rag/` | Heading-aware chunks, fastembed MiniLM (ONNX, CPU), LanceDB, a lexical re-rank, and cited answers or extractive fallback. |
| Brief | `brief/` | Facts are computed from the app DB. The summary comes from a template, or an LLM restricted to the facts. Jinja2 HTML with Matplotlib charts → WeasyPrint PDF. |
| LLM | `llm/` | Provider registry (Gemini, Groq, OpenRouter, Ollama, Anthropic), BYOK first, fallback across providers and a SQLite response cache. Nothing requires a key. |
| UI | `app/` + `ui/` | The Streamlit pages are thin. Formatting, queries and figures live in `ui/`, where they are unit-tested. |

## Runtime contract of the app

The app needs only `artifacts/<d>/tables/*.parquet`, `manifest.json` and `artifacts/<d>/rag/`.
It never writes to the warehouse, never calls a data source, and never executes SQL that has
not passed the gate. Every page degrades gracefully:
- missing artifacts → a build hint;
- no LLM → dashboards, forecasts, brief and extractive document search still work;
- an LLM error → the table and chart are still shown.

## Scheduling

`.github/workflows/refresh.yml` runs daily. It runs `make pipeline` for every domain, then the
test suite against the fresh build, and commits `artifacts/` if anything changed. The ETag
cache, held in `actions/cache`, avoids re-downloading the Canada Vigilance ZIP when it has not
changed; `git pull` brings the new build to a local clone.
