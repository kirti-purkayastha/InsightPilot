# Running InsightPilot

InsightPilot is run locally; there is no hosted demo. The app reads only the committed
`artifacts/`, so a fresh clone shows real data straight away, with no downloads or keys.

## Locally (uv)

```bash
make setup
```

```bash
make app
```

The dashboard opens on http://localhost:8501. To rebuild the data from the live sources first,
run `make pipeline` (or `make pipeline SAMPLE=1` to use the bundled samples offline).

## Docker

```bash
docker compose up --build
```

```bash
docker compose --profile pipeline run --rm pipeline
```

The first command serves the app on http://localhost:8501. The second rebuilds the data from
live sources inside a container. The image installs only the app dependencies (no dbt or
statsforecast), pre-downloads the embedding model and runs as a non-root user.

## AI features (optional)

Copy `.env.example` to `.env` and add any free key (Gemini, Groq, OpenRouter) or point
`OLLAMA_API_BASE` at a local Ollama. Without a key the app runs in no-key mode, and a key can
also be pasted into the sidebar for the current session only. `.env` is git-ignored.

## Data refresh

`.github/workflows/refresh.yml` rebuilds the data daily and commits `artifacts/` when it
changes; `git pull` brings the latest build to your clone. It needs **Settings → Actions →
General → Workflow permissions: Read and write**, and no secrets: every source is public.
