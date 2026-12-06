"""Eval harness: result comparison, recorded replay, the full run and the report."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pandas as pd
import pytest

from insightpilot.core.appdb import materialise_app_db, open_app_db
from insightpilot.core.registry import get_domain, list_domains
from insightpilot.evals.compare import normalise, results_match
from insightpilot.evals.nl2sql_eval import export_prompts, load_questions, run_eval
from insightpilot.evals.rag_eval import RetrievalResult, hit_rate, mrr
from insightpilot.evals.recorded import RecordedCompletion
from insightpilot.evals.report import render_markdown, save_run
from insightpilot.llm.client import LLMClient
from insightpilot.llm.providers import ProviderConfig
from insightpilot.nl2sql.validator import validate_sql


def test_normalise() -> None:
    assert normalise(pd.Timestamp("2024-01-01")) == "2024-01-01"
    assert normalise(dt.date(2024, 1, 1)) == "2024-01-01"
    assert normalise(dt.datetime(2024, 1, 1, 5)) == "2024-01-01T05:00:00"
    assert normalise(float("nan")) is None and normalise(pd.NaT) is None
    assert normalise(3) == 3.0 and normalise(" a ") == "a" and normalise(True) is True


def test_results_match_rules() -> None:
    gold = pd.DataFrame({"k": ["a", "b"], "n": [1, 2]})
    assert results_match(gold, pd.DataFrame({"name": ["b", "a"], "total": [2.0, 1.0]}))
    assert not results_match(gold, pd.DataFrame({"k": ["b", "a"], "n": [2, 1]}), ordered=True)
    assert results_match(gold, gold.assign(extra=[9, 9]))  # extra columns allowed
    assert not results_match(gold, gold[["k"]])  # missing column
    assert not results_match(gold, gold.head(1))  # wrong row count
    assert not results_match(gold, pd.DataFrame({"k": ["a", "b"], "n": [2, 1]}))  # misaligned
    assert results_match(gold.head(0), pd.DataFrame({"x": []}))
    swapped = pd.DataFrame({"n": [1, 1], "m": [1, 1]})
    assert results_match(swapped, swapped[["m", "n"]])


def test_retrieval_metrics() -> None:
    rs = [RetrievalResult("a", "q", ["d"], 1), RetrievalResult("b", "q", ["d"], 2),
          RetrievalResult("c", "q", ["d"], None)]  # fmt: skip
    assert hit_rate(rs, 1) == pytest.approx(1 / 3) and hit_rate(rs, 4) == pytest.approx(2 / 3)
    assert mrr(rs) == pytest.approx(0.5)


@pytest.mark.parametrize("name", list_domains())
def test_golden_questions_are_valid(name: str) -> None:
    dom = get_domain(name)
    questions = load_questions(dom.paths.pack_dir / "eval_questions.yaml")
    assert len(questions) >= 25
    for q in questions:
        validate_sql(q.sql, dom.config.nl2sql.tables)


def test_oracle_replay_scores_perfectly(trained_root: Path, tmp_path: Path) -> None:
    """Replaying the gold SQL through the recorded-response path must score 100%."""
    dom = get_domain("canada_macro", trained_root)
    materialise_app_db(dom.paths)
    con = open_app_db(dom.paths)
    questions = load_questions(dom.paths.pack_dir / "eval_questions.yaml")
    prompts = export_prompts(dom.config, con, questions)
    replies = {
        str(p["hash"]): f"```sql\n{q.sql}\n```" for p, q in zip(prompts, questions, strict=True)
    }
    replay = RecordedCompletion(replies)
    llm = LLMClient([ProviderConfig("recorded", "recorded", None, None)], completion_fn=replay)
    run = run_eval(dom.config, con, questions, llm, "oracle")
    assert run.accuracy == 1.0 and not replay.pending

    empty = RecordedCompletion({})
    llm = LLMClient([ProviderConfig("recorded", "recorded", None, None)], completion_fn=empty)
    missing = run_eval(dom.config, con, questions[:2], llm, "nothing")
    assert missing.counts() == {"llm_error": 2}
    assert empty.write_pending(tmp_path / "p.jsonl") == 2

    canned = {str(p["hash"]): "```sql\nselect -999 as x\n```" for p in prompts[:2]}
    canned[str(prompts[2]["hash"])] = "```sql\nselect * from nope\n```"
    wrong = RecordedCompletion(canned)
    llm = LLMClient([ProviderConfig("recorded", "recorded", None, None)], completion_fn=wrong)
    bad = run_eval(dom.config, con, questions[:3], llm, "wrong")
    assert bad.counts() == {"wrong": 2, "unsafe": 1}
    con.close()

    runs = tmp_path / "runs"
    retrieval = {"n": 1, "k": 4, "hit_at_1": 1.0, "hit_at_k": 1.0, "mrr": 1.0, "results": []}
    for r in (run, bad):
        save_run(
            runs,
            {"domain": r.domain, "label": r.label, "nl2sql": r.to_dict(), "retrieval": retrieval},
        )
    md = render_markdown(runs)
    assert "| canada_macro | oracle | 28 | **100%**" in md and "### canada_macro / wrong" in md
    assert json.loads((runs / "canada_macro__oracle.json").read_text())["nl2sql"]["n"] == 28


def test_recorded_from_missing_file(tmp_path: Path) -> None:
    assert RecordedCompletion.from_file(tmp_path / "none.json").responses == {}
