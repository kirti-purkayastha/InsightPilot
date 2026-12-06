# Deploying (free)

The app reads only the committed `artifacts/`, so any host that can run Streamlit works.

## Streamlit Community Cloud (recommended)

1. Push the repository to GitHub (public).
2. On share.streamlit.io choose **New app**, pick the repo and branch, and set the main file to
   `app/Home.py`.
3. **Advanced settings → Python 3.12.** Dependencies are installed from `pyproject.toml`/`uv.lock`,
   and system packages (Pango for the PDF) from `packages.txt`.
4. Optional: under **Secrets**, add any of
   ```toml
   GEMINI_API_KEY = "..."
   GROQ_API_KEY = "..."
   OPENROUTER_API_KEY = "..."
   ```
   Without secrets the app runs in no-key mode, and visitors can paste their own key in the
   sidebar (kept in their session only).
5. Copy the app URL into the README's *Live demo* line.

The daily `refresh.yml` workflow commits new artifacts, and Streamlit Cloud redeploys on push.
The first visit after a deploy downloads the 87 MB embedding model once, for document search.

## Hugging Face Spaces (Docker)

1. Create a Space with SDK **Docker**.
2. Push this repository to the Space, adding this front matter to the top of the Space's
   README:
   ```yaml
   ---
   title: InsightPilot
   sdk: docker
   app_port: 8501
   ---
   ```
3. Add keys under **Settings → Variables and secrets** (optional).

The `Dockerfile` installs only the app dependencies (no dbt or statsforecast) and pre-downloads
the embedding model. It runs as a non-root user.

## Docker anywhere

```bash
docker compose up --build
```

```bash
docker compose --profile pipeline run --rm pipeline
```

The second command rebuilds the data from live sources inside a container.

## Enabling the data refresh

`refresh.yml` needs **Settings → Actions → General → Workflow permissions: Read and write** so it
can commit refreshed artifacts. It needs no secrets: every source is public.
