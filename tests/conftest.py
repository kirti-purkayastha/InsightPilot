"""Shared fixtures. ``built_root`` runs the sample pipeline once per test session."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def make_root(tmp: Path) -> Path:
    """A throw-away project root that shares the repo's domain packs and dbt project."""
    for name in ("domains", "dbt", "pyproject.toml"):
        (tmp / name).symlink_to(REPO / name)
    return tmp


@pytest.fixture(scope="session")
def built_root(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """Ingest the shipped samples and build dbt for every domain in a temp root."""
    from insightpilot.core.registry import get_domain, list_domains
    from insightpilot.pipeline.ingest import run_ingest
    from insightpilot.pipeline.transform import run_transform

    root = make_root(tmp_path_factory.mktemp("root"))
    old = os.environ.get("INSIGHTPILOT_HOME")
    os.environ["INSIGHTPILOT_HOME"] = str(root)
    try:
        for name in list_domains(root):
            domain = get_domain(name, root)
            run_ingest(domain, sample=True)
            run_transform(domain, docs=True)
        yield root
    finally:
        if old is None:
            os.environ.pop("INSIGHTPILOT_HOME", None)
        else:
            os.environ["INSIGHTPILOT_HOME"] = old
