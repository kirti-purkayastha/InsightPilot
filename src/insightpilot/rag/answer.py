"""Answer a question from the document corpus with numbered citations.

With an LLM: grounded answer citing [n]. Without one: the top passages themselves
(extractive mode), so the feature still works with no key."""

from __future__ import annotations

import re
from dataclasses import dataclass

from insightpilot.llm.client import LLMClient, LLMError
from insightpilot.llm.prompts import RAG_SYSTEM
from insightpilot.rag.index import Hit, Retriever

MIN_SCORE = 0.2  # below this cosine similarity a passage is treated as irrelevant


@dataclass
class Citation:
    """A numbered source shown under the answer."""

    number: int
    title: str
    heading: str
    source_url: str
    publisher: str
    retrieved: str
    excerpt: str
    score: float


@dataclass
class RagAnswer:
    """Answer text, its citations, and how it was produced."""

    question: str
    text: str
    citations: list[Citation]
    mode: str  # "llm" | "extractive" | "no_match"
    provider: str | None = None

    @property
    def cited_numbers(self) -> set[int]:
        """Citation numbers actually referenced in the answer text."""
        return {int(n) for n in re.findall(r"\[(\d+)\]", self.text)}


def _clip(text: str, limit: int = 700) -> str:
    """Shorten at a word boundary."""
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + " …"


def _citations(hits: list[Hit]) -> list[Citation]:
    return [
        Citation(i, h.chunk.title, h.chunk.heading, h.chunk.source_url, h.chunk.publisher,
                 h.chunk.retrieved, h.chunk.text, round(h.score, 3))
        for i, h in enumerate(hits, start=1)
    ]  # fmt: skip


def format_sources(citations: list[Citation]) -> str:
    """Numbered source block for the prompt."""
    return "\n\n".join(
        f"[{c.number}] {c.title}" + (f" — {c.heading}" if c.heading else "") + f"\n{c.excerpt}"
        for c in citations
    )


def answer_question(
    question: str, retriever: Retriever, llm: LLMClient | None, k: int = 4
) -> RagAnswer:
    """Retrieve, then answer with the LLM if available, else return the passages."""
    hits = [h for h in retriever.search(question, k) if h.score >= MIN_SCORE]
    if not hits:
        return RagAnswer(
            question, "No relevant passage found in the document library.", [], "no_match"
        )
    citations = _citations(hits)
    if llm is not None and llm.available:
        messages = [
            {"role": "system", "content": RAG_SYSTEM.format(sources=format_sources(citations))},
            {"role": "user", "content": question},
        ]
        try:
            resp = llm.complete(messages, max_tokens=600)
            used = {int(n) for n in re.findall(r"\[(\d+)\]", resp.text)}
            kept = [c for c in citations if c.number in used] or citations
            return RagAnswer(question, resp.text, kept, "llm", resp.provider)
        except LLMError:
            pass
    top = citations[0]
    text = (
        "No LLM is configured, so here are the most relevant passages. "
        f"Best match [1] from {top.title}:\n\n> " + _clip(top.excerpt).replace("\n", "\n> ")
    )
    return RagAnswer(question, text, citations, "extractive")
