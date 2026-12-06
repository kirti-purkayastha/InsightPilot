# InsightPilot app image. The app only reads the published artifacts (artifacts/), so the
# image needs no pipeline dependencies. Build: docker build -t insightpilot .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_NO_CACHE=1 \
    UV_LINK_MODE=copy \
    HF_HUB_DISABLE_XET=1 \
    INSIGHTPILOT_HOME=/app

# WeasyPrint needs Pango for the PDF brief.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 fonts-dejavu-core curl \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir "uv>=0.9,<1"

WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
RUN uv sync --frozen --no-dev
COPY app ./app
COPY .streamlit ./.streamlit
COPY domains ./domains
COPY dbt ./dbt
COPY artifacts ./artifacts

# Fetch the small embedding model at build time so document search works offline.
ARG PREFETCH_EMBEDDINGS=1
RUN if [ "$PREFETCH_EMBEDDINGS" = "1" ]; then \
      uv run --no-sync python -c "from insightpilot.rag.embed import embed; embed(['warm up'])"; \
    fi

# Only the directories the app writes to are owned by the runtime user (a recursive chown
# would copy every layer and double the image size).
RUN useradd --create-home app && mkdir -p data .cache && chown -R app data .cache
USER app
EXPOSE 8501
HEALTHCHECK CMD curl -fs http://localhost:8501/_stcore/health || exit 1
CMD ["uv", "run", "--no-sync", "streamlit", "run", "app/Home.py", "--server.port=8501", "--server.address=0.0.0.0"]
