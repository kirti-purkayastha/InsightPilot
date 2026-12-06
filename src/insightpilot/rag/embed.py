"""Sentence embeddings via fastembed (ONNX, CPU, no torch): all-MiniLM-L6-v2, 384 dims."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from functools import lru_cache

import numpy as np

from insightpilot.core.paths import project_root

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EmbedFn = Callable[[Sequence[str]], np.ndarray]


@lru_cache(maxsize=1)
def _model() -> object:
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")  # plain CDN download works behind proxies
    from fastembed import TextEmbedding

    cache = os.environ.get("FASTEMBED_CACHE_PATH", str(project_root() / ".cache" / "fastembed"))
    return TextEmbedding(MODEL_NAME, cache_dir=cache)


def embed(texts: Sequence[str]) -> np.ndarray:
    """L2-normalised embeddings, shape (n, 384), float32."""
    model = _model()
    vectors = np.asarray(list(model.embed(list(texts))), dtype=np.float32)  # type: ignore[attr-defined]
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(norms == 0, 1.0, norms)
