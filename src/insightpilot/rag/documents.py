"""Domain documents: fetching public pages to Markdown and loading them with metadata.

Each document is ``domains/<name>/docs/<slug>.md`` with a small front-matter block::

    ---
    title: ...
    source_url: https://...
    publisher: ...
    retrieved: 2026-12-06
    ---
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

from insightpilot.core.config import DocSource
from insightpilot.core.logging import get_logger

log = get_logger(__name__)
_FRONT = re.compile(r"^---\n(.*?)\n---\n", re.S)


@dataclass(frozen=True)
class Document:
    """A loaded document."""

    doc_id: str
    title: str
    source_url: str
    publisher: str
    retrieved: str
    text: str


def slugify(text: str) -> str:
    """File-system friendly slug."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]


def parse_document(path: Path) -> Document:
    """Read a Markdown document with front matter."""
    raw = path.read_text(encoding="utf-8")
    match = _FRONT.match(raw)
    meta = yaml.safe_load(match.group(1)) if match else {}
    body = raw[match.end() :] if match else raw
    return Document(
        doc_id=path.stem,
        title=str(meta.get("title", path.stem)),
        source_url=str(meta.get("source_url", "")),
        publisher=str(meta.get("publisher", "")),
        retrieved=str(meta.get("retrieved", "")),
        text=body.strip(),
    )


def load_documents(docs_dir: Path) -> list[Document]:
    """All Markdown documents in ``docs_dir``, sorted by id."""
    return [parse_document(p) for p in sorted(docs_dir.glob("*.md"))]


def html_to_markdown(html: str, url: str) -> str:
    """Extract the main content of a page as Markdown (boilerplate removed)."""
    import trafilatura

    text = trafilatura.extract(
        html, url=url, output_format="markdown", include_tables=True, include_links=False
    )
    if not text:
        raise ValueError(f"No main content extracted from {url}")
    return text


def slice_section(text: str, start: str | None, end: str | None) -> str:
    """Keep the part of ``text`` from ``start`` (inclusive) to ``end`` (exclusive)."""
    if start:
        i = text.find(start)
        if i < 0:
            raise ValueError(f"start marker not found: {start!r}")
        text = text[i:]
    if end:
        j = text.find(end)
        if j < 0:
            raise ValueError(f"end marker not found: {end!r}")
        text = text[:j]
    return text


def write_document(docs_dir: Path, source: DocSource, body: str, retrieved: date) -> Path:
    """Write a fetched page as a Markdown document with provenance front matter."""
    docs_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "title": source.title,
        "source_url": source.url,
        "publisher": source.publisher,
        "retrieved": retrieved.isoformat(),
    }
    path = docs_dir / f"{slugify(source.title)}.md"
    front = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True)
    path.write_text(f"---\n{front}---\n\n{body.strip()}\n", encoding="utf-8")
    return path


def fetch_documents(docs_dir: Path, sources: list[DocSource]) -> list[Path]:
    """Download every configured source page and save it as Markdown."""
    from insightpilot.ingest.http import make_client, with_retries

    written = []
    with make_client() as client:
        for source in sources:

            def _get(url: str = source.url) -> str:
                resp = client.get(url)
                resp.raise_for_status()
                return resp.text

            html = with_retries(_get)
            body = slice_section(
                html_to_markdown(html, source.url), source.start_marker, source.end_marker
            )
            written.append(write_document(docs_dir, source, body, date.today()))
            log.info("fetched document", extra={"url": source.url})
    return written
