"""Split Markdown documents into overlapping, heading-aware chunks."""

from __future__ import annotations

import re
from dataclasses import dataclass

from insightpilot.rag.documents import Document

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")


@dataclass(frozen=True)
class Chunk:
    """A retrievable passage with enough metadata to cite it."""

    chunk_id: str
    doc_id: str
    title: str
    source_url: str
    publisher: str
    retrieved: str
    heading: str
    text: str


def _blocks(text: str) -> list[tuple[str, str]]:
    """Paragraph blocks, each tagged with the nearest preceding heading."""
    heading = ""
    out: list[tuple[str, str]] = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        first = para.splitlines()[0]
        if match := _HEADING.match(first):
            heading = match.group(2).strip()
            rest = "\n".join(para.splitlines()[1:]).strip()
            if not rest:
                continue
            para = rest
        out.append((heading, para))
    return out


def _split_long(para: str, size: int) -> list[str]:
    """Split one oversize paragraph on sentence boundaries (hard-cut as a last resort)."""
    sentences = re.split(r"(?<=[.!?;])\s+", para)
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        while len(sentence) > size:
            pieces.append(sentence[:size])
            sentence = sentence[size:]
        if current and len(current) + len(sentence) + 1 > size:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return pieces


def chunk_document(doc: Document, chunk_chars: int = 1200, overlap: int = 200) -> list[Chunk]:
    """Greedy-pack paragraphs up to ``chunk_chars``; carry ~``overlap`` chars of the previous
    chunk into the next so a fact split across a boundary stays retrievable."""
    units: list[tuple[str, str]] = []
    for heading, para in _blocks(doc.text):
        units.extend((heading, piece) for piece in _split_long(para, chunk_chars))
    chunks: list[Chunk] = []
    buf: list[str] = []
    buf_heading = ""

    def flush() -> None:
        body = "\n\n".join(buf).strip()
        if body:
            chunks.append(
                Chunk(
                    chunk_id=f"{doc.doc_id}#{len(chunks)}",
                    doc_id=doc.doc_id,
                    title=doc.title,
                    source_url=doc.source_url,
                    publisher=doc.publisher,
                    retrieved=doc.retrieved,
                    heading=buf_heading,
                    text=body,
                )
            )

    for heading, para in units:
        size = sum(len(p) + 2 for p in buf)
        if buf and size + len(para) > chunk_chars:
            flush()
            tail = buf[-1][-overlap:] if overlap else ""
            buf = [tail] if tail and len(tail) + len(para) <= chunk_chars else []
        if not buf or not buf_heading:
            buf_heading = heading
        buf.append(para)
    flush()
    return chunks
