"""HTTP helpers: a polite client, retries, and conditional (cached) downloads."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

import httpx

from insightpilot import __version__
from insightpilot.core.logging import get_logger

log = get_logger(__name__)
USER_AGENT = f"InsightPilot/{__version__} (+https://github.com/kirti-purkayastha/InsightPilot)"
_T = TypeVar("_T")


def make_client(timeout: float = 60.0) -> httpx.Client:
    """An ``httpx`` client with an honest User-Agent and redirects enabled."""
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(timeout, connect=20.0),
        follow_redirects=True,
    )


def with_retries(fn: Callable[[], _T], attempts: int = 4, base_delay: float = 2.0) -> _T:
    """Call ``fn``; on transient HTTP/network errors retry with exponential backoff."""
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            retriable = not isinstance(exc, httpx.HTTPStatusError) or (
                exc.response.status_code in {429, 500, 502, 503, 504}
            )
            if not retriable or attempt == attempts:
                raise
            delay = base_delay * 2 ** (attempt - 1)
            log.warning(
                "retrying request", extra={"attempt": attempt, "delay_s": delay, "error": str(exc)}
            )
            time.sleep(delay)
    raise RuntimeError("unreachable")  # pragma: no cover


def get_json(client: httpx.Client, url: str, params: dict[str, Any] | None = None) -> Any:
    """GET ``url`` and decode JSON, with retries."""

    def _do() -> Any:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        return resp.json()

    return with_retries(_do)


def download_if_changed(client: httpx.Client, url: str, dest: Path) -> bool:
    """Download ``url`` to ``dest`` unless the server reports it unchanged.

    Stores ``ETag``/``Last-Modified`` in ``<dest>.meta.json`` and sends them back as
    conditional headers. Returns ``True`` if a new file was written.
    """
    meta_path = dest.with_name(dest.name + ".meta.json")
    meta: dict[str, str] = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    headers = {}
    if dest.exists():
        if etag := meta.get("etag"):
            headers["If-None-Match"] = etag
        if modified := meta.get("last_modified"):
            headers["If-Modified-Since"] = modified

    def _do() -> bool:
        with client.stream("GET", url, headers=headers) as resp:
            if resp.status_code == 304:
                return False
            resp.raise_for_status()
            tmp = dest.with_suffix(dest.suffix + ".part")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes(1 << 20):
                    fh.write(chunk)
            tmp.replace(dest)
            new_meta = {
                "url": url,
                "etag": resp.headers.get("etag", ""),
                "last_modified": resp.headers.get("last-modified", ""),
                "bytes": str(dest.stat().st_size),
            }
            meta_path.write_text(json.dumps(new_meta, indent=2))
            return True

    changed = with_retries(_do)
    log.info("download", extra={"url": url, "changed": changed, "dest": str(dest)})
    return changed
