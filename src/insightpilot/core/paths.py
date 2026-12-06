"""Filesystem layout. Everything is relative to the project root so the repo is relocatable."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def project_root() -> Path:
    """Locate the project root: ``INSIGHTPILOT_HOME`` or the nearest parent with ``domains/``."""
    env = os.getenv("INSIGHTPILOT_HOME")
    if env:
        return Path(env).resolve()
    for candidate in [Path.cwd(), *Path.cwd().parents, *Path(__file__).resolve().parents]:
        if (candidate / "domains").is_dir() and (candidate / "pyproject.toml").is_file():
            return candidate
    raise FileNotFoundError("Could not find the InsightPilot root; set INSIGHTPILOT_HOME.")


@dataclass(frozen=True)
class DomainPaths:
    """All paths belonging to one domain pack."""

    root: Path
    domain: str

    @property
    def pack_dir(self) -> Path:
        """Domain pack definition (config, ingest script, docs)."""
        return self.root / "domains" / self.domain

    @property
    def data_dir(self) -> Path:
        """Working data for the domain (git-ignored)."""
        return self.root / "data" / self.domain

    @property
    def raw_dir(self) -> Path:
        """Raw landing zone: ingestor output and manual file drops."""
        return self.data_dir / "raw"

    @property
    def cache_dir(self) -> Path:
        """Download cache (e.g. upstream ZIPs) and HTTP state."""
        return self.data_dir / "cache"

    @property
    def warehouse(self) -> Path:
        """Full DuckDB warehouse built by dbt."""
        return self.data_dir / "warehouse.duckdb"

    @property
    def artifacts_dir(self) -> Path:
        """Small, committed/published outputs the app reads."""
        return self.root / "artifacts" / self.domain

    @property
    def app_tables_dir(self) -> Path:
        """Published app tables (Parquet, zstd): marts + ML outputs + metadata."""
        return self.artifacts_dir / "tables"

    @property
    def app_manifest(self) -> Path:
        """Manifest describing the published app tables."""
        return self.artifacts_dir / "manifest.json"

    @property
    def app_db(self) -> Path:
        """Local read-only DuckDB file materialised from the published Parquet tables."""
        return self.data_dir / "app.duckdb"

    @property
    def rag_dir(self) -> Path:
        """Vector index for retrieval."""
        return self.artifacts_dir / "rag"

    @property
    def docs_dir(self) -> Path:
        """Source documents for retrieval."""
        return self.pack_dir / "docs"

    def ensure(self) -> DomainPaths:
        """Create the writable directories and return self."""
        for p in (self.raw_dir, self.cache_dir, self.artifacts_dir):
            p.mkdir(parents=True, exist_ok=True)
        return self


def domain_paths(domain: str, root: Path | None = None) -> DomainPaths:
    """Paths for ``domain`` under ``root`` (defaults to :func:`project_root`)."""
    return DomainPaths(root or project_root(), domain)
