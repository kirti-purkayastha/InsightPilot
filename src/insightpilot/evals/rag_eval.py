"""Retrieval eval: does the right source document appear in the top-k passages?"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from insightpilot.rag.index import Retriever


@dataclass
class RetrievalResult:
    """Rank of the first passage from an expected document (None if not in top k)."""

    id: str
    question: str
    expected: list[str]
    rank: int | None


def load_rag_questions(path: Path) -> list[dict[str, object]]:
    """Read ``eval_rag.yaml``: items with id, question and expected_docs (doc ids)."""
    return list((yaml.safe_load(path.read_text()) or {}).get("questions", []))


def run_retrieval_eval(
    retriever: Retriever, questions: list[dict[str, object]], k: int
) -> list[RetrievalResult]:
    """Score each question by the rank of the first relevant passage."""
    out = []
    for q in questions:
        expected = [str(e) for e in q["expected_docs"]]  # type: ignore[attr-defined]
        hits = retriever.search(str(q["question"]), k)
        rank = next((i for i, h in enumerate(hits, 1) if h.chunk.doc_id in expected), None)
        out.append(RetrievalResult(str(q["id"]), str(q["question"]), expected, rank))
    return out


def hit_rate(results: list[RetrievalResult], k: int) -> float:
    """Share of questions with a relevant passage in the top ``k``."""
    return sum(r.rank is not None and r.rank <= k for r in results) / max(len(results), 1)


def mrr(results: list[RetrievalResult]) -> float:
    """Mean reciprocal rank."""
    return sum(1 / r.rank for r in results if r.rank) / max(len(results), 1)
