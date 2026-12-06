"""Build and query the per-domain vector index (LanceDB, stored under artifacts/<domain>/rag).

The index is built offline by the pipeline and shipped with the artifacts, so the app only
embeds the question at query time."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

import lancedb
import pyarrow as pa
from lancedb.query import LanceVectorQueryBuilder

from insightpilot.core.config import RagSpec
from insightpilot.core.logging import get_logger
from insightpilot.rag.chunking import Chunk, chunk_document
from insightpilot.rag.documents import load_documents
from insightpilot.rag.embed import MODEL_NAME, EmbedFn, embed

log = get_logger(__name__)
TABLE = "chunks"
META_FILE = "index_meta.json"


LEXICAL_WEIGHT = 0.3
MIN_CANDIDATES = 50
_STOP = {
    "what", "which", "when", "where", "does", "did", "the", "and", "for", "with", "that",
    "this", "from", "have", "has", "how", "much", "many", "must", "about", "into", "their",
    "there", "would", "could", "should", "been", "were", "they", "them", "your", "canada",
}  # fmt: skip


def _terms(text: str) -> set[str]:
    """Lower-case content words with a crude plural strip; numbers of any length are kept
    because dates and section numbers are exactly what embeddings blur."""
    out = set()
    for token in re.findall(r"[a-z0-9]+(?:\.[0-9]+)*", text.lower()):
        if token in _STOP or (len(token) <= 2 and not token.isdigit()):
            continue
        out.add(token[:-1] if len(token) > 4 and token.endswith("s") else token)
    return out


def lexical_overlap(question: str, chunk: Chunk) -> float:
    """Share of the question's content words present in the chunk's title/heading/text.
    Rescues exact cues that embeddings blur (dates, section numbers, drug names)."""
    q = _terms(question)
    if not q:
        return 0.0
    return len(q & _terms(f"{chunk.title} {chunk.heading} {chunk.text}")) / len(q)


class IndexMissingError(FileNotFoundError):
    """No index has been built for this domain."""


@dataclass(frozen=True)
class Hit:
    """A retrieved chunk and its similarity (cosine, higher is closer)."""

    chunk: Chunk
    score: float


def build_index(
    docs_dir: Path, rag_dir: Path, spec: RagSpec, embed_fn: EmbedFn = embed, force: bool = False
) -> dict[str, object]:
    """Chunk every document in ``docs_dir``, embed and write a fresh index to ``rag_dir``."""
    docs = load_documents(docs_dir)
    chunks = [c for d in docs for c in chunk_document(d, spec.chunk_chars, spec.chunk_overlap)]
    if not chunks:
        raise ValueError(f"No documents to index in {docs_dir}")
    corpus_hash = hashlib.sha256(
        json.dumps([[c.chunk_id, c.title, c.heading, c.text] for c in chunks]).encode()
    ).hexdigest()[:16]
    model = MODEL_NAME if embed_fn is embed else getattr(embed_fn, "__name__", "custom")
    meta_path = rag_dir / META_FILE
    if not force and meta_path.exists():
        old = json.loads(meta_path.read_text())
        if old.get("corpus_sha256") == corpus_hash and old.get("model") == model:
            log.info("rag index up to date", extra={"dir": str(rag_dir)})
            return dict(old)
    vectors = embed_fn([f"{c.title}\n{c.heading}\n{c.text}" for c in chunks])
    rows = [{**asdict(c), "vector": v.tolist()} for c, v in zip(chunks, vectors, strict=True)]
    if rag_dir.exists():
        shutil.rmtree(rag_dir)
    rag_dir.mkdir(parents=True)
    db = lancedb.connect(str(rag_dir))
    dim = int(vectors.shape[1])
    schema = pa.schema(
        [(name, pa.string()) for name in Chunk.__dataclass_fields__]
        + [("vector", pa.list_(pa.float32(), dim))]
    )
    db.create_table(TABLE, data=rows, schema=schema)
    meta: dict[str, object] = {
        "model": model,
        "dim": dim,
        "documents": len(docs),
        "chunks": len(chunks),
        "corpus_sha256": corpus_hash,
    }
    (rag_dir / META_FILE).write_text(json.dumps(meta, indent=2) + "\n")
    log.info(
        "rag index built",
        extra={"dir": str(rag_dir), "documents": len(docs), "chunks": len(chunks)},
    )
    return meta


class Retriever:
    """Cosine top-k search over a built index."""

    def __init__(self, rag_dir: Path, embed_fn: EmbedFn = embed) -> None:
        if not (rag_dir / META_FILE).exists():
            raise IndexMissingError(f"No RAG index at {rag_dir}; run `insightpilot index`.")
        self.meta = json.loads((rag_dir / META_FILE).read_text())
        self.table = lancedb.connect(str(rag_dir)).open_table(TABLE)
        self.embed_fn = embed_fn

    def search(self, question: str, k: int = 4) -> list[Hit]:
        """Top-``k`` chunks: vector candidates re-ranked by cosine + lexical overlap."""
        vector = self.embed_fn([question])[0]
        query = self.table.search(vector.tolist())
        assert isinstance(query, LanceVectorQueryBuilder)
        rows = query.distance_type("cosine").limit(max(k, MIN_CANDIDATES)).to_list()
        fields = Chunk.__dataclass_fields__
        hits = [
            Hit(Chunk(**{f: row[f] for f in fields}), 1.0 - float(row["_distance"])) for row in rows
        ]
        ranked = sorted(
            hits,
            key=lambda h: h.score + LEXICAL_WEIGHT * lexical_overlap(question, h.chunk),
            reverse=True,
        )
        return ranked[:k]
