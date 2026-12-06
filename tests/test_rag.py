"""Documents, chunking, indexing, retrieval and cited answers (offline: fake embedder)."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from insightpilot.core.config import DocSource, RagSpec
from insightpilot.core.registry import get_domain, list_domains
from insightpilot.llm.client import LLMClient
from insightpilot.llm.providers import ProviderConfig
from insightpilot.rag.answer import answer_question
from insightpilot.rag.chunking import chunk_document
from insightpilot.rag.documents import (
    Document,
    html_to_markdown,
    load_documents,
    parse_document,
    slice_section,
    slugify,
    write_document,
)
from insightpilot.rag.index import IndexMissingError, Retriever, build_index, lexical_overlap
from tests.conftest import REPO

DIM = 256


def fake_embed(texts: Sequence[str]) -> np.ndarray:
    """Deterministic bag-of-words hashing embedder (stands in for the ONNX model)."""
    out = np.zeros((len(texts), DIM), dtype=np.float32)
    for i, text in enumerate(texts):
        for tok in re.findall(r"[a-z0-9]+", text.lower()):
            out[i, int(hashlib.md5(tok.encode()).hexdigest(), 16) % DIM] += 1.0
    norms = np.linalg.norm(out, axis=1, keepdims=True)
    return out / np.where(norms == 0, 1, norms)


SOURCES = {
    "Shortage rules": "# Shortages\n\nA manufacturer must post a shortage within five days.\n\n"
    "## Discontinuation\n\nDiscontinuation must be posted 180 days before the sale stops.",
    "Reaction reporting": "# Serious reactions\n\nSerious adverse reactions are reported "
    "within 15 days.\n\n" + ("Filler sentence about unrelated things. " * 80),
}


@pytest.fixture
def docs_dir(tmp_path: Path) -> Path:
    d = tmp_path / "docs"
    for title, body in SOURCES.items():
        src = DocSource(url=f"https://example.org/{slugify(title)}", title=title, publisher="Test")
        write_document(d, src, body, date(2026, 1, 2))
    return d


def test_document_round_trip(docs_dir: Path) -> None:
    docs = load_documents(docs_dir)
    assert [d.doc_id for d in docs] == ["reaction-reporting", "shortage-rules"]
    doc = parse_document(docs_dir / "shortage-rules.md")
    assert doc.publisher == "Test" and doc.retrieved == "2026-01-02"
    assert doc.text.startswith("# Shortages")


def test_slice_section() -> None:
    assert slice_section("a START b END c", "START", "END") == "START b "
    assert slice_section("abc", None, None) == "abc"
    with pytest.raises(ValueError):
        slice_section("abc", "zzz", None)
    with pytest.raises(ValueError):
        slice_section("abc", None, "zzz")


def test_html_to_markdown() -> None:
    html = "<html><body><article><h1>Title</h1>" + "<p>Real content sentence here.</p>" * 20
    assert "Real content" in html_to_markdown(html + "</article></body></html>", "https://x.org")
    with pytest.raises(ValueError):
        html_to_markdown("<html></html>", "https://x.org")


def test_chunking_keeps_headings_and_size() -> None:
    doc = Document("d", "T", "u", "p", "r", SOURCES["Reaction reporting"])
    chunks = chunk_document(doc, chunk_chars=400, overlap=50)
    assert len(chunks) > 3
    assert all(len(c.text) <= 400 + 60 for c in chunks)
    assert chunks[0].heading == "Serious reactions"
    assert len({c.chunk_id for c in chunks}) == len(chunks)


def test_index_and_retrieve(docs_dir: Path, tmp_path: Path) -> None:
    rag_dir = tmp_path / "rag"
    with pytest.raises(IndexMissingError):
        Retriever(rag_dir, fake_embed)
    meta = build_index(docs_dir, rag_dir, RagSpec(chunk_chars=500, chunk_overlap=50), fake_embed)
    assert meta["documents"] == 2 and meta["dim"] == DIM
    hits = Retriever(rag_dir, fake_embed).search("how many days to post a shortage", k=2)
    assert hits[0].chunk.doc_id == "shortage-rules"
    with pytest.raises(ValueError):
        build_index(tmp_path / "empty", tmp_path / "rag2", RagSpec(), fake_embed)


def test_lexical_overlap_uses_numbers() -> None:
    doc = Document("d", "Announcement June 10, 2026", "u", "p", "r", "text")
    chunk = chunk_document(doc)[0]
    assert lexical_overlap("June 10 announcement", chunk) == 1.0
    assert lexical_overlap("the", chunk) == 0.0


def test_answers_with_and_without_llm(docs_dir: Path, tmp_path: Path) -> None:
    rag_dir = tmp_path / "rag"
    build_index(docs_dir, rag_dir, RagSpec(chunk_chars=500, chunk_overlap=50), fake_embed)
    retriever = Retriever(rag_dir, fake_embed)
    question = "When must a shortage be posted?"

    extractive = answer_question(question, retriever, None)
    assert extractive.mode == "extractive" and extractive.citations

    def fake(**kwargs: Any) -> Any:
        assert "[1]" in kwargs["messages"][0]["content"]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content="Within five days [1]."))])  # fmt: skip

    llm = LLMClient([ProviderConfig("f", "f/1", "k", None)], completion_fn=fake)
    ans = answer_question(question, retriever, llm)
    assert ans.mode == "llm" and ans.cited_numbers == {1}
    assert [c.number for c in ans.citations] == [1]

    def down(**_: Any) -> Any:
        raise RuntimeError("down")

    broken = LLMClient([ProviderConfig("f", "f/1", "k", None)], completion_fn=down)
    assert answer_question(question, retriever, broken).mode == "extractive"
    assert answer_question("zzqx qqzz", retriever, None).mode == "no_match"


@pytest.mark.parametrize("name", list_domains(REPO))
def test_shipped_index_matches_docs(name: str) -> None:
    """The committed index covers every committed document of the pack."""
    dom = get_domain(name, REPO)
    retriever = Retriever(dom.paths.rag_dir, fake_embed)
    assert retriever.meta["documents"] == len(load_documents(dom.paths.docs_dir))
    assert retriever.meta["dim"] == 384


def test_index_skips_unchanged_corpus(docs_dir: Path, tmp_path: Path) -> None:
    rag_dir = tmp_path / "rag"
    spec = RagSpec(chunk_chars=500, chunk_overlap=50)
    first = build_index(docs_dir, rag_dir, spec, fake_embed)
    stamp = (rag_dir / "index_meta.json").stat().st_mtime_ns
    assert build_index(docs_dir, rag_dir, spec, fake_embed) == first
    assert (rag_dir / "index_meta.json").stat().st_mtime_ns == stamp
    build_index(docs_dir, rag_dir, spec, fake_embed, force=True)
    assert (rag_dir / "index_meta.json").stat().st_mtime_ns != stamp
