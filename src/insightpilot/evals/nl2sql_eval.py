"""Run the golden-question NL2SQL eval for one domain and one LLM client."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import duckdb
import yaml
from pydantic import BaseModel, ConfigDict

from insightpilot.core.config import DomainConfig
from insightpilot.evals.compare import results_match
from insightpilot.evals.recorded import messages_hash
from insightpilot.llm.client import LLMClient, LLMError, Messages
from insightpilot.nl2sql.executor import execute
from insightpilot.nl2sql.generator import build_messages, generate_and_run
from insightpilot.nl2sql.schema import build_schema_context
from insightpilot.nl2sql.validator import validate_sql


class GoldenQuestion(BaseModel):
    """One golden question with hand-written SQL."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    question: str
    sql: str
    category: str = "general"
    ordered: bool = False


def load_questions(path: Path) -> list[GoldenQuestion]:
    """Read ``eval_questions.yaml``."""
    raw = yaml.safe_load(path.read_text()) or {}
    questions = [GoldenQuestion(**q) for q in raw.get("questions", [])]
    ids = [q.id for q in questions]
    if len(ids) != len(set(ids)):
        raise ValueError(f"Duplicate question ids in {path}")
    return questions


@dataclass
class QuestionResult:
    """Outcome for one question."""

    id: str
    category: str
    question: str
    status: str  # correct | wrong | unsafe | sql_error | llm_error
    predicted_sql: str | None
    error: str | None
    attempts: int
    latency_s: float


@dataclass
class EvalRun:
    """All results for one (domain, provider) pair."""

    domain: str
    label: str
    results: list[QuestionResult] = field(default_factory=list)

    @property
    def accuracy(self) -> float:
        return sum(r.status == "correct" for r in self.results) / max(len(self.results), 1)

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for r in self.results:
            out[r.status] = out.get(r.status, 0) + 1
        return out

    def to_dict(self) -> dict[str, object]:
        return {
            "domain": self.domain,
            "label": self.label,
            "n": len(self.results),
            "accuracy": round(self.accuracy, 4),
            "counts": self.counts(),
            "results": [asdict(r) for r in self.results],
        }


def export_prompts(
    config: DomainConfig, con: duckdb.DuckDBPyConnection, questions: list[GoldenQuestion]
) -> list[dict[str, object]]:
    """The exact first-attempt prompts the app would send, with their hashes (no gold SQL)."""
    schema = build_schema_context(con, config.nl2sql.tables)
    rows: list[dict[str, object]] = []
    for q in questions:
        messages: Messages = build_messages(q.question, schema, config.nl2sql)
        rows.append({"id": q.id, "hash": messages_hash(messages), "messages": messages})
    return rows


def run_eval(
    config: DomainConfig,
    con: duckdb.DuckDBPyConnection,
    questions: list[GoldenQuestion],
    llm: LLMClient,
    label: str,
    max_repairs: int = 1,
) -> EvalRun:
    """Generate, validate, execute and score every question."""
    schema = build_schema_context(con, config.nl2sql.tables)
    spec = config.nl2sql
    run = EvalRun(config.name, label)
    for q in questions:
        gold_sql = validate_sql(q.sql, spec.tables, spec.row_limit)
        gold = execute(con, gold_sql, spec.timeout_s).frame
        start = time.perf_counter()
        try:
            gen = generate_and_run(
                q.question, llm=llm, con=con, schema=schema, spec=spec, max_repairs=max_repairs
            )
        except LLMError as exc:
            run.results.append(
                QuestionResult(q.id, q.category, q.question, "llm_error", None, str(exc)[:300], 0,
                               time.perf_counter() - start)
            )  # fmt: skip
            continue
        elapsed = time.perf_counter() - start
        if gen.result is not None:
            status = "correct" if results_match(gold, gen.result.frame, q.ordered) else "wrong"
        elif gen.error and ("not allowed" in gen.error or "not available" in gen.error):
            status = "unsafe"
        else:
            status = "sql_error"
        run.results.append(
            QuestionResult(q.id, q.category, q.question, status, gen.sql, gen.error,
                           len(gen.attempts), elapsed)
        )  # fmt: skip
    return run
