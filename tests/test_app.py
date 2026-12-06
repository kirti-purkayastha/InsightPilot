"""Headless smoke test: every app page renders for every domain with no LLM configured."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from tests.conftest import REPO

PAGES = [
    "views/overview.py",
    "views/explore.py",
    "views/forecasts.py",
    "views/statistics.py",
    "views/ask.py",
    "views/brief.py",
]


@pytest.fixture(scope="module")
def app_root(trained_root: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A private copy of the built root. The app holds read-only, config-locked DuckDB
    connections for the life of the process; DuckDB shares one instance per file, so other
    tests must not open the same files afterwards."""
    from insightpilot.core.registry import get_domain, list_domains
    from insightpilot.rag.index import build_index
    from tests.conftest import make_root
    from tests.test_rag import fake_embed

    root = make_root(tmp_path_factory.mktemp("approot"))
    shutil.copytree(trained_root / "artifacts", root / "artifacts")
    for name in list_domains(root):
        dom = get_domain(name, root)
        build_index(dom.paths.docs_dir, dom.paths.rag_dir, dom.config.rag, fake_embed)
    return root


@pytest.fixture(autouse=True)
def no_llm(monkeypatch: pytest.MonkeyPatch, app_root: Path) -> None:
    monkeypatch.setenv("INSIGHTPILOT_HOME", str(app_root))
    for var in (
        "GEMINI_API_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "OLLAMA_API_BASE",
        "ANTHROPIC_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)


@pytest.mark.parametrize("domain", ["drug_shortages", "canada_macro"])
@pytest.mark.parametrize("page", PAGES)
def test_page_renders(domain: str, page: str) -> None:
    at = AppTest.from_file(str(REPO / "app" / "Home.py"), default_timeout=120)
    at.session_state["domain"] = domain
    at.run()
    at.switch_page(page).run()
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]
    if page.endswith("ask.py"):
        assert any("No AI model is configured" in i.value for i in at.info)
