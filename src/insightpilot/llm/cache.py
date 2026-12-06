"""Tiny SQLite cache for LLM responses (deterministic prompts at temperature 0)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from pathlib import Path
from typing import Any


def cache_key(model: str, messages: list[dict[str, str]], params: dict[str, Any]) -> str:
    """Stable hash of everything that determines a completion."""
    blob = json.dumps({"model": model, "messages": messages, "params": params}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


class ResponseCache:
    """Thread-safe key/value store in a single SQLite file."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._con = sqlite3.connect(str(path), check_same_thread=False)
        self._con.execute("create table if not exists cache (key text primary key, value text)")
        self._con.commit()

    def get(self, key: str) -> str | None:
        """Cached value or ``None``."""
        with self._lock:
            row = self._con.execute("select value from cache where key = ?", (key,)).fetchone()
        return None if row is None else str(row[0])

    def set(self, key: str, value: str) -> None:
        """Store a value."""
        with self._lock:
            self._con.execute("insert or replace into cache values (?, ?)", (key, value))
            self._con.commit()
