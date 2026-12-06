"""Executive brief: facts, template/AI summary, HTML and PDF."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from insightpilot.brief.facts import collect_facts
from insightpilot.brief.narrative import summary, template_summary
from insightpilot.brief.render import build_brief, chart_png, render_html
from insightpilot.core.config import ChartSpec
from insightpilot.core.registry import get_domain
from insightpilot.llm.client import LLMClient
from insightpilot.llm.providers import ProviderConfig
from insightpilot.ui.service import DomainService


def fake_llm(text: str | None) -> LLMClient:
    def fn(**_: Any) -> Any:
        if text is None:
            raise RuntimeError("down")
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])

    return LLMClient([ProviderConfig("f", "f/1", "k", None)], completion_fn=fn)


@pytest.fixture(scope="module", params=["drug_shortages", "canada_macro"])
def svc(request: pytest.FixtureRequest, trained_root: Path) -> DomainService:
    return DomainService(get_domain(request.param, trained_root))


def test_facts_and_template(svc: DomainService) -> None:
    facts = collect_facts(svc)
    assert facts.kpis and facts.forecasts and facts.data_as_of != "unknown"
    assert (
        facts.anomalies.empty or facts.anomalies[["target_id", "series_id"]].duplicated().sum() == 0
    )
    bullets = template_summary(facts)
    assert any(f.label in b for f in facts.forecasts for b in bullets)
    text = facts.as_prompt_text()
    assert "KPIs:" in text and "Forecasts" in text


def test_summary_sources(svc: DomainService) -> None:
    facts = collect_facts(svc)
    assert summary(facts, None)[1] == "template"
    assert summary(facts, fake_llm("- One fact.\n- Two facts."))[0] == ["One fact.", "Two facts."]
    assert summary(facts, fake_llm(None))[1] == "template"  # model down -> template
    assert summary(facts, fake_llm("no bullets here"))[1] == "template"
    assert summary(facts, LLMClient([]))[1] == "template"


def test_html_escapes_and_pdf(svc: DomainService, tmp_path: Path) -> None:
    facts = collect_facts(svc)
    html = render_html(svc, facts, fake_llm("- **Bold** <script>x</script>"))
    assert "<strong>Bold</strong>" in html and "<script>x" not in html
    assert "data:image/png;base64," in html
    pdf = build_brief(svc, None, tmp_path / "b.pdf")
    assert pdf.startswith(b"%PDF") and (tmp_path / "b.pdf").stat().st_size == len(pdf)


def test_chart_png_empty() -> None:
    import pandas as pd

    spec = ChartSpec(id="t", title="t", sql="-", x="x", y="y")
    assert chart_png(spec, pd.DataFrame(columns=["x", "y"])).startswith("data:image/png")
    bar = ChartSpec(id="t", title="t", sql="-", kind="bar", x="x", y="y", color="c")
    frame = pd.DataFrame({"x": [2020, 2021], "y": [1, 2], "c": ["a", "Other"]})
    assert chart_png(bar, frame).startswith("data:image/png")
