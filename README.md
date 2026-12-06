# InsightPilot

**An AI analytics copilot you can point at any public dataset.** Scheduled pipeline → tested dbt
models → honest forecasts and anomaly alerts → a Streamlit dashboard where you can ask questions
in plain English (safe, read-only SQL) or ask the source documents (cited answers) → a one-click
executive PDF brief. It ships with two real Canadian domains and runs at **$0**.

[![CI](https://github.com/kirti-purkayastha/InsightPilot/actions/workflows/ci.yml/badge.svg)](https://github.com/kirti-purkayastha/InsightPilot/actions/workflows/ci.yml)
[![Data refresh](https://github.com/kirti-purkayastha/InsightPilot/actions/workflows/refresh.yml/badge.svg)](https://github.com/kirti-purkayastha/InsightPilot/actions/workflows/refresh.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![Coverage 97%](https://img.shields.io/badge/coverage-97%25-brightgreen)
![License MIT](https://img.shields.io/badge/license-MIT-lightgrey)

**Live demo:** _add your Streamlit Community Cloud URL here after deploying (see [docs/deploy.md](docs/deploy.md))_

![InsightPilot tour](assets/demo.gif)

## What it does

- **Real data, end to end.** 1.15 M Health Canada adverse-reaction reports (Canada Vigilance) and
  17 years of Bank of Canada rates, inflation and FX: ingested, deduplicated and modelled in
  dbt + DuckDB, with 72 data tests.
- **Forecasts that are honest about skill.** Each series is backtested on rolling origins against
  a seasonal-naive baseline. Models beat the baseline by 32–77% MAE. Where a random walk is as
  good (USD/CAD), the app says so and uses it.
- **Ask the data, safely.** Plain English → SQL that must pass an AST safety gate (one SELECT,
  allow-listed tables, no file/system functions, row limit, timeout) on a read-only database.
  **100% / 96% execution accuracy** on 58 golden questions.
- **Ask the documents, with citations.** Hybrid retrieval over the regulations and central-bank
  publications behind each domain. Every claim cites its source; without a model you get the
  passages themselves.
- **New domain = one folder.** YAML config + an ingest script + documents. No core code changes.
  Free LLMs (Gemini, Groq, OpenRouter, Ollama), and it works with **no key at all**.

## Architecture

```mermaid
flowchart LR
  subgraph Sources[Public sources]
    CV[Health Canada<br/>Canada Vigilance ZIP]
    BOC[Bank of Canada<br/>Valet API]
    DOCS[Regulations &<br/>publications]
  end
  subgraph Pipeline[Pipeline: typer CLI, daily GitHub Action]
    ING[ingest<br/>Parquet] --> DBT[dbt + DuckDB<br/>staging → marts<br/>72 tests]
    DBT --> ML[forecast + backtest<br/>statsforecast<br/>anomalies STL / robust z]
    ML --> EXP[export<br/>Parquet + manifest]
    DOCS --> IDX[chunk + embed<br/>LanceDB]
  end
  CV --> ING
  BOC --> ING
  EXP --> APP
  IDX --> APP
  subgraph APP[Streamlit app: read-only]
    OV[Overview / Explore] 
    FC[Forecasts & anomalies]
    ASK[Ask the data<br/>NL→SQL gate]
    RAG[Ask the docs<br/>cited answers]
    PDF[Executive brief PDF]
  end
  LLM[(LiteLLM<br/>Gemini · Groq · OpenRouter · Ollama<br/>optional)] -.-> ASK
  LLM -.-> RAG
  LLM -.-> PDF
```

More in [docs/architecture.md](docs/architecture.md).

## Quickstart

```bash
git clone https://github.com/kirti-purkayastha/InsightPilot && cd InsightPilot
```

```bash
make setup          # uv sync (Python 3.11+) + pre-commit
```

```bash
make app            # dashboard on http://localhost:8501 from the committed data
```

```bash
make all            # optional: rebuild everything from live sources, then lint + tests
```

The app runs straight from the committed artifacts; `make all` re-downloads and rebuilds them
(it downloads the full Canada Vigilance extract; `make all SAMPLE=1` uses the bundled real samples offline and overwrites `artifacts/`; `git checkout artifacts` restores the published build). Docker:
`docker compose up`. To turn on the AI features, copy `.env.example` to `.env` and add any free
key, or paste one into the app's sidebar.

## Results (real data)

| | Drug safety (Canada Vigilance to 2024-11-30) | Canadian macro (Valet to 2026-12-04) |
|---|---|---|
| Data | 1,154,017 reports → 824k after dedup; 20 dbt models, 53 tests pass | 10 series, 18.8k observations; 7 models, 19 tests pass |
| Forecast skill vs seasonal naive (MAE) | total **+50%**, serious **+48%**, general disorders **+44%** | CPI y/y **+68%**, CPI-trim **+77%**, USD/CAD naive wins (random walk) |
| Anomalies | Nov 2024 surge: 12,321 reports vs ~8,729 expected | 38 FX shocks, incl. March 2020 |
| NL→SQL execution accuracy | **30 / 30** | **27 / 28** |
| Retrieval hit@4 (hit@1) | 100% (100%) | 100% (60%) |

NL→SQL accuracy was measured with Claude answering the exact app prompts, which are stored in
[`evals/recorded/`](evals/recorded). Free-tier providers have not been run yet. See
[evals/results.md](evals/results.md), [docs/model_card.md](docs/model_card.md) and
[docs/data_card.md](docs/data_card.md).

| Overview | Forecasts | Ask the documents |
|---|---|---|
| ![](assets/overview.png) | ![](assets/forecasts.png) | ![](assets/ask_docs.png) |

Sample briefs: [drug safety](assets/sample_brief_drug_shortages.pdf) ·
[macro](assets/sample_brief_canada_macro.pdf).

## Add a new domain in 1 day

```
domains/my_domain/
  config.yaml          # sources, KPIs (SQL), charts, explore, forecast & anomaly targets,
                       # NL2SQL allow-list + examples, RAG sources, brief layout
  ingest.py            # one BaseIngestor subclass: fetch_live() and fetch_sample()
  docs/                # Markdown documents (or list URLs and run `insightpilot fetch-docs`)
  eval_questions.yaml  # golden questions with hand-written SQL
dbt/models/my_domain/  # staging → marts, with tests and column docs
```

Then run `insightpilot run-all my_domain`. The domain switcher picks it up and nothing in
`src/` changes. There is a step-by-step guide in
[docs/adding_a_domain.md](docs/adding_a_domain.md).

## Decisions worth knowing

- **DuckDB + Parquet, not a server database.** The whole warehouse is a file, and the app reads
  a 2 MB published artifact, so it runs on free hosting.
- **Two independent SQL safety layers.** The sqlglot AST gate stops unsafe SQL, and the database
  is opened read-only with external access off. Either one alone blocks `DROP TABLE`.
- **The baseline is a first-class model.** Tie-breaks go to the simpler model, and "the naive
  forecast won" is reported, not hidden.
- **Reports ≠ incidence.** Adverse-reaction counts describe reporting behaviour, and the app says
  so wherever they appear.

All 18 decisions are in [docs/decisions.md](docs/decisions.md).

## Limitations

- **Shortage data needs an account.** Health Product Shortages Canada requires an account (and
  blocks automated access), so the shortage tables stay empty until you drop an export in
  `data/drug_shortages/raw/manual/` (see the [domain README](domains/drug_shortages/README.md)).
  Every other figure is live.
- **The Canada Vigilance extract lags.** It is published monthly with a lag; the latest extract
  ends 2024-11-30.
- **Retrieval mixes up near-duplicate documents.** Dated rate announcements are almost
  identical, so retrieval ranks the right one first only 60% of the time (100% in the top 4).
- **Free-tier models are untested.** Their NL→SQL accuracy is unmeasured until you add keys and
  run `make eval`. Expect lower numbers than the recorded Claude run.

## Roadmap

1. Run the eval with each free provider and publish the comparison.
2. Date-aware retrieval (metadata filters for "October 2026").
3. Conformal prediction intervals and a per-ingredient forecast grid.
4. A third domain (e.g. Statistics Canada labour force) to prove the 1-day claim publicly.

## Project docs

[Architecture](docs/architecture.md) · [Data card](docs/data_card.md) ·
[Model card](docs/model_card.md) · [Decisions](docs/decisions.md) ·
[Evals](evals/results.md) · [Deploy](docs/deploy.md) · [Demo script](docs/demo_script.md) ·
[Interview notes](docs/interview_notes.md) · [Adding a domain](docs/adding_a_domain.md)

Data: Contains information from Health Canada's Canada Vigilance Adverse Reaction Online Database,
licensed under the Open Government Licence – Canada. Bank of Canada data reproduced with
attribution under the Bank of Canada Terms of Use; no endorsement implied. Not for clinical or
investment decisions. Code: MIT.
