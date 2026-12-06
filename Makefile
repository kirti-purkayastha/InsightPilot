# InsightPilot — common tasks. Override the domain with: make all DOMAIN=canada_macro
DOMAIN ?= drug_shortages
DOMAINS ?= drug_shortages canada_macro bc_surgery
# SAMPLE=1 builds from the small real samples shipped in each pack (fast, offline)
SAMPLE_FLAG := $(if $(SAMPLE),--sample,)
RUN := uv run
IP := $(RUN) insightpilot

.PHONY: powerbi pipeline screenshots help setup ingest transform train index artifacts app test lint typecheck dbt-test brief eval all clean

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-12s %s\n", $$1, $$2}'

setup:  ## Install all dependencies (incl. pipeline extras) and git hooks
	uv sync --extra pipeline
	$(RUN) pre-commit install || true

ingest:  ## Download/refresh raw data for DOMAIN
	$(IP) ingest $(DOMAIN)

transform:  ## Build dbt models + run dbt tests for DOMAIN
	$(IP) transform $(DOMAIN)

train:  ## Backtest + forecast + anomaly detection for DOMAIN
	$(IP) train $(DOMAIN)

index:  ## Build the RAG vector index for DOMAIN
	$(IP) index $(DOMAIN)

artifacts:  ## Export the compact app database for DOMAIN
	$(IP) export $(DOMAIN)

app:  ## Run the Streamlit app
	$(RUN) streamlit run app/Home.py

brief:  ## Render the executive brief PDF for DOMAIN
	$(IP) brief $(DOMAIN)

eval:  ## Run the NL2SQL + RAG evaluation harness for DOMAIN
	$(IP) eval $(DOMAIN)

test:  ## Run the test suite with coverage
	$(RUN) pytest

lint:  ## Ruff lint + format check
	$(RUN) ruff check .
	$(RUN) ruff format --check .

typecheck:  ## mypy (strict) on src/
	$(RUN) mypy

pipeline:  ## ingest -> dbt -> train -> export -> index -> brief for every domain
	for d in $(DOMAINS); do $(IP) run-all $$d $(SAMPLE_FLAG) || exit 1; done

powerbi:  ## Write Power Query (M) files for DOMAIN's exported tables to powerbi/
	$(RUN) python scripts/make_powerbi_queries.py $(DOMAIN)

screenshots:  ## Refresh assets/*.png from a running app (make app in another shell)
	$(RUN) python scripts/screenshots.py

all: setup pipeline lint typecheck test  ## Fresh clone -> data -> models -> checks

clean:  ## Remove build outputs (keeps raw downloads)
	rm -rf dbt/target dbt/logs .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage
