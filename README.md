# InsightPilot

**An AI analytics copilot you can point at any public dataset.** Scheduled pipeline → tested dbt
models → honest forecasts and anomaly alerts → a Streamlit dashboard where you can ask questions
in plain English (safe, read-only SQL) or ask the source documents (cited answers) → a one-click
executive PDF brief. It ships with three real Canadian domains, including BC surgical wait times
with population rates and control charts, and runs at **$0**.

[![CI](https://github.com/kirti-purkayastha/InsightPilot/actions/workflows/ci.yml/badge.svg)](https://github.com/kirti-purkayastha/InsightPilot/actions/workflows/ci.yml)
[![Data refresh](https://github.com/kirti-purkayastha/InsightPilot/actions/workflows/refresh.yml/badge.svg)](https://github.com/kirti-purkayastha/InsightPilot/actions/workflows/refresh.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![Coverage 97%](https://img.shields.io/badge/coverage-97%25-brightgreen)
![License MIT](https://img.shields.io/badge/license-MIT-lightgrey)

![InsightPilot tour](assets/demo.gif)

## What it does

- **Real data, end to end.** Three public sources, ingested, deduplicated and modelled in dbt +
  DuckDB with 109 data tests:
  * 1.15 M Health Canada adverse-reaction reports (Canada Vigilance);
  * 17 years of BC surgical wait times by health authority, hospital and procedure, linked to
    BC Stats populations;
  * 17 years of Bank of Canada rates, inflation and FX.
- **Health-system statistics, done properly.** Population rates per 100,000 with exact Poisson
  intervals, exact rate-ratio tests with Holm correction, and XmR control charts with the
  standard special-cause rules. Each result comes with a plain-English explanation and its
  caveats, such as crude rates and suppressed small cells.
- **Forecasts that are honest about skill.** Each series is backtested on rolling origins against
  a seasonal-naive baseline. Models beat the baseline by 32–77% MAE. Where a random walk is as
  good (USD/CAD), the app says so and uses it.
- **Ask the data, safely.** Plain English → SQL that must pass an AST safety gate (one SELECT,
  allow-listed tables, no file/system functions, row limit, timeout) on a read-only database.
  **96% execution accuracy** (81/84) on golden questions across the three domains.
- **Ask the documents, with citations.** Hybrid retrieval over the regulations and central-bank
  publications behind each domain. Every claim cites its source; without a model you get the
  passages themselves.
- **Power BI too.** A companion kit (Power Query, DAX measures, theme, build guide) rebuilds
  the BC analysis in Power BI from the same Parquet files.
- **New domain = one folder.** YAML config + an ingest script + documents. No core code changes.
  Free LLMs (Gemini, Groq, OpenRouter, Ollama), and it works with **no key at all**.

## Architecture

```mermaid
flowchart LR
  subgraph Sources[Public sources]
    CV[Health Canada<br/>Canada Vigilance ZIP]
    BOC[Bank of Canada<br/>Valet API]
    BC[BC Ministry of Health<br/>surgical wait times<br/>+ BC Stats / StatCan population]
    DOCS[Regulations &<br/>publications]
  end
  subgraph Pipeline[Pipeline: typer CLI, daily GitHub Action]
    ING[ingest<br/>Parquet] --> DBT[dbt + DuckDB<br/>staging → marts<br/>109 tests]
    DBT --> ML[forecast + backtest<br/>statsforecast<br/>anomalies STL / robust z<br/>SPC + exact rate tests]
    ML --> EXP[export<br/>Parquet + manifest]
    DOCS --> IDX[chunk + embed<br/>LanceDB]
  end
  CV --> ING
  BOC --> ING
  BC --> ING
  EXP --> APP
  IDX --> APP
  subgraph APP[Streamlit app: read-only]
    OV[Overview / Explore] 
    FC[Forecasts & anomalies]
    ST[Statistics<br/>SPC · rates]
    ASK[Ask the data<br/>NL→SQL gate]
    RAG[Ask the docs<br/>cited answers]
    PDF[Executive brief PDF]
  end
  LLM[(LiteLLM<br/>Gemini · Groq · OpenRouter · Ollama<br/>optional)] -.-> ASK
  LLM -.-> RAG
  LLM -.-> PDF
  EXP --> PBI[Power BI kit<br/>optional]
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

The app runs straight from the committed artifacts; `make all` re-downloads the full Canada
Vigilance extract and rebuilds them. `make all SAMPLE=1` uses the bundled real samples offline
(it overwrites `artifacts/`; `git checkout artifacts` restores the published build). Docker:
`docker compose up`. To turn on the AI features, copy `.env.example` to `.env` and add any free
key, or paste one into the app's sidebar. More in [docs/running.md](docs/running.md).

## Results (real data)

| | Drug safety (Canada Vigilance to 2024-11-30) | BC surgery (wait times to 2026/27 Q1) | Canadian macro (Valet to 2026-12-04) |
|---|---|---|---|
| Data | 1,154,017 reports → 824k after dedup; 23 dbt models, 59 tests | 166k hospital × procedure × quarter rows, 6 health authorities; 12 models, 31 tests | 10 series, 18.8k observations; 7 models, 19 tests |
| Forecast skill vs seasonal naive (MAE) | total **+50%**, serious **+48%**, general disorders **+44%** | waitlist **+44%**, median wait **+8%**; completed cases: naive wins (stable seasonality). 2025/26 forecast within **0.03%** of the published annual total | CPI y/y **+68%**, CPI-trim **+77%**, USD/CAD: naive wins (random walk) |
| Statistics | reports per 100k by age and gender (StatCan); control charts on monthly volume and serious share | completed surgeries per 100k by health authority, exact tests vs rest of BC (Holm); control charts on waitlists and waits | – |
| NL→SQL execution accuracy | **30 / 30** | **24 / 26** | **27 / 28** |
| Retrieval hit@4 (hit@1) | 100% (100%) | 100% (100%) | 100% (60%) |

NL→SQL accuracy was measured with Claude answering the exact app prompts, which are stored in
[`evals/recorded/`](evals/recorded). Free-tier providers have not been run yet. See
[evals/results.md](evals/results.md), [docs/model_card.md](docs/model_card.md) and
[docs/data_card.md](docs/data_card.md).

| Overview | Forecasts | Ask the documents |
|---|---|---|
| ![](assets/overview.png) | ![](assets/forecasts.png) | ![](assets/ask_docs.png) |

| Control chart (BC waitlist) | Rates with exact tests |
|---|---|
| ![](assets/statistics_spc.png) | ![](assets/statistics_rates.png) |

Sample briefs: [drug safety](assets/sample_brief_drug_shortages.pdf) ·
[BC surgery](assets/sample_brief_bc_surgery.pdf) · [macro](assets/sample_brief_canada_macro.pdf).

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
  a few MB of published Parquet per domain, so a laptop or a small container is enough.
- **Two independent SQL safety layers.** The sqlglot AST gate stops unsafe SQL, and the database
  is opened read-only with external access off. Either one alone blocks `DROP TABLE`.
- **The baseline is a first-class model.** Tie-breaks go to the simpler model, and "the naive
  forecast won" is reported, not hidden.
- **Reports ≠ incidence.** Adverse-reaction counts describe reporting behaviour, and the app says
  so wherever they appear.
- **Statistics are computed in the pipeline, not the app.** SPC limits, exact intervals and
  Holm-adjusted tests are unit-tested Python. The app and Power BI only display them.

All 25 decisions are in [docs/decisions.md](docs/decisions.md).

## Limitations

- **Shortage data needs an account.** Health Product Shortages Canada requires an account (and
  blocks automated access), so the shortage tables stay empty until you drop an export in
  `data/drug_shortages/raw/manual/` (see the [domain README](domains/drug_shortages/README.md)).
  Every other figure is live.
- **The Canada Vigilance extract lags.** It is published monthly with a lag; the latest extract
  ends 2024-11-30.
- **Retrieval mixes up near-duplicate documents.** Dated rate announcements are almost
  identical, so retrieval ranks the right one first only 60% of the time (100% in the top 4).
- **BC rates are crude.** Surgeries are counted where they are performed and divided by where
  people live, without age standardisation. The quarterly series also has a gap: 2025/26 is
  published only as an annual total. See the [domain README](domains/bc_surgery/README.md).
- **The Power BI kit is untested in Power BI.** It was written on Linux and is checked only
  against the exported schemas.
- **Free-tier models are untested.** Their NL→SQL accuracy is unmeasured until you add keys and
  run `make eval`. Expect lower numbers than the recorded Claude run.

## Roadmap

1. Run the eval with each free provider and publish the comparison.
2. Date-aware retrieval (metadata filters for "October 2026").
3. Conformal prediction intervals and a per-ingredient forecast grid.
4. Age-standardised BC rates (needs procedure counts by age group, which are not published).

## Project docs

[Architecture](docs/architecture.md) · [Data card](docs/data_card.md) ·
[Model card](docs/model_card.md) · [Decisions](docs/decisions.md) ·
[Evals](evals/results.md) · [Running it](docs/running.md) · [Demo script](docs/demo_script.md) ·
[Interview notes](docs/interview_notes.md) · [Adding a domain](docs/adding_a_domain.md) ·
[Power BI](powerbi/README.md)

Data: Contains information from Health Canada's Canada Vigilance Adverse Reaction Online Database,
licensed under the Open Government Licence – Canada. Population estimates: Statistics Canada
(Statistics Canada Open Licence). Contains information licensed under the Open Government
Licence – British Columbia (BC Surgical Wait Times; BC Stats population estimates). Bank of Canada data reproduced with
attribution under the Bank of Canada Terms of Use; no endorsement implied. Not for clinical or
investment decisions. Code: MIT.
