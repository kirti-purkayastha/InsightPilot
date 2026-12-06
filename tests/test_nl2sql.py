"""Schema context, generation with repair, charts and the assistant on real sample data."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import duckdb
import pandas as pd
import pytest

from insightpilot.core.appdb import materialise_app_db, open_app_db
from insightpilot.core.registry import get_domain
from insightpilot.llm.client import LLMClient, LLMError
from insightpilot.llm.providers import ProviderConfig
from insightpilot.nl2sql.assistant import DataAssistant, frame_to_text
from insightpilot.nl2sql.charts import choose_chart
from insightpilot.nl2sql.generator import build_messages, extract_sql, generate_and_run
from insightpilot.nl2sql.schema import build_schema_context


def scripted(*replies: str) -> tuple[LLMClient, list[Any]]:
    """LLM client that returns ``replies`` in order and records the prompts."""
    seen: list[Any] = []
    it = iter(replies)

    def fn(**kwargs: Any) -> Any:
        seen.append(kwargs["messages"])
        try:
            text = next(it)
        except StopIteration as exc:
            raise RuntimeError("no more replies") from exc
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])

    return LLMClient([ProviderConfig("fake", "fake/1", "k", None)], completion_fn=fn), seen


@pytest.fixture(scope="module")
def drug(trained_root: Path) -> Iterator[tuple[Any, duckdb.DuckDBPyConnection]]:
    dom = get_domain("drug_shortages", trained_root)
    materialise_app_db(dom.paths)
    con = open_app_db(dom.paths)
    yield dom, con
    con.close()


def test_extract_sql() -> None:
    assert extract_sql("Here:\n```sql\nselect 1;\n```\nthanks") == "select 1"
    assert extract_sql("```\nselect 2\n```") == "select 2"
    assert extract_sql("select 3;") == "select 3"


def test_schema_context_lists_docs_and_values(drug: Any) -> None:
    dom, con = drug
    ctx = build_schema_context(con, dom.config.nl2sql.tables)
    assert "TABLE agg_reports_monthly" in ctx
    assert "'MAH'" in ctx  # low-cardinality values are listed
    assert "[range " in ctx
    assert ctx == build_schema_context(con, dom.config.nl2sql.tables)  # deterministic
    assert "secret" not in build_schema_context(con, ["secret"])


def test_generate_repairs_once(drug: Any) -> None:
    dom, con = drug
    llm, seen = scripted(
        "```sql\nselect nope from agg_reports_monthly\n```",
        "```sql\nselect sum(n_reports) as n from agg_reports_monthly\n```",
    )
    out = generate_and_run("total?", llm=llm, con=con, schema="S", spec=dom.config.nl2sql)
    assert out.ok and len(out.attempts) == 2 and out.attempts[0].error
    assert "failed" in seen[1][-1]["content"]


def test_generate_rejects_unsafe_and_stops(drug: Any) -> None:
    dom, con = drug
    llm, _ = scripted("```sql\ndrop table agg_reports_monthly\n```", "```sql\nselect * from x\n```")
    out = generate_and_run("bad", llm=llm, con=con, schema="S", spec=dom.config.nl2sql)
    assert not out.ok and out.sql == "select * from x" and "not available" in (out.error or "")


def test_generate_keeps_first_error_when_repair_unavailable(drug: Any) -> None:
    dom, con = drug
    llm, _ = scripted("```sql\nselect nope from agg_reports_monthly\n```")
    out = generate_and_run("q", llm=llm, con=con, schema="S", spec=dom.config.nl2sql)
    assert not out.ok and len(out.attempts) == 1


def test_generate_propagates_missing_llm(drug: Any) -> None:
    dom, con = drug
    with pytest.raises(LLMError):
        generate_and_run("q", llm=LLMClient([]), con=con, schema="S", spec=dom.config.nl2sql)


def test_prompt_contains_guidance_and_examples(drug: Any) -> None:
    dom, _ = drug
    system = build_messages("q", "SCHEMA", dom.config.nl2sql)[0]["content"]
    assert "SCHEMA" in system and "Q: How many reports" in system


def test_assistant_end_to_end(drug: Any) -> None:
    dom, con = drug
    llm, seen = scripted(
        "```sql\nselect month, n_reports from agg_reports_monthly order by month\n```",
        "Reports are rising.",
    )
    answer = DataAssistant(dom.config, con, llm).ask("monthly reports")
    assert answer.frame is not None and len(answer.frame) > 1
    assert answer.explanation == "Reports are rising."
    assert answer.chart is not None and answer.chart.kind == "line"
    assert "Result (" in seen[1][1]["content"]


def test_assistant_survives_explanation_failure(drug: Any) -> None:
    dom, con = drug
    llm, _ = scripted("```sql\nselect 1 as x\n```")
    answer = DataAssistant(dom.config, con, llm).ask("one")
    assert answer.frame is not None and answer.explanation is None


def test_assistant_failed_query(drug: Any) -> None:
    dom, con = drug
    llm, _ = scripted("```sql\nselect * from nope\n```", "```sql\nselect * from nope\n```")
    answer = DataAssistant(dom.config, con, llm).ask("x")
    assert answer.frame is None and answer.query.error


def test_choose_chart() -> None:
    ts = pd.DataFrame({"m": pd.to_datetime(["2024-01-01", "2024-02-01"]), "n": [1, 2]})
    assert choose_chart(ts).kind == "line"  # type: ignore[union-attr]
    split = ts.assign(k=["a", "b"])
    assert choose_chart(split).color == "k"  # type: ignore[union-attr]
    assert choose_chart(pd.DataFrame({"k": ["a", "b"], "n": [1, 2]})).kind == "bar"  # type: ignore[union-attr]
    assert choose_chart(pd.DataFrame({"y": [2022, 2023], "n": [1.0, 2.0]})).x == "y"  # type: ignore[union-attr]
    assert choose_chart(pd.DataFrame({"n": [1]})) is None
    assert choose_chart(pd.DataFrame({"a": ["x", "y"], "b": ["z", "w"]})) is None
    many = pd.DataFrame(
        {"m": pd.to_datetime(["2024-01-01"] * 2), "a": ["x", "y"], "b": ["z", "w"], "n": [1, 2]}
    )
    assert choose_chart(many) is None
    assert choose_chart(pd.DataFrame({"k": [str(i) for i in range(40)], "n": range(40)})) is None


def test_frame_to_text() -> None:
    assert frame_to_text(pd.DataFrame()) == "(no rows)"
    assert "a" in frame_to_text(pd.DataFrame({"a": [1]}))
