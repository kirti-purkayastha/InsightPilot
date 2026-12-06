"""Structured (key=value / JSON) logging used across the pipeline."""

from __future__ import annotations

import json
import logging
import os
import sys
from typing import Any

_RESERVED = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {"message"}


class _StructuredFormatter(logging.Formatter):
    """Render records as JSON (``INSIGHTPILOT_LOG_JSON=1``) or as readable key=value lines."""

    def __init__(self, as_json: bool) -> None:
        super().__init__()
        self.as_json = as_json

    def format(self, record: logging.LogRecord) -> str:
        extra = {k: v for k, v in record.__dict__.items() if k not in _RESERVED}
        if self.as_json:
            payload: dict[str, Any] = {
                "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
                "level": record.levelname.lower(),
                "logger": record.name,
                "event": record.getMessage(),
                **extra,
            }
            return json.dumps(payload, default=str)
        fields = " ".join(f"{k}={v}" for k, v in extra.items())
        return f"{record.levelname:<7} {record.name}: {record.getMessage()} {fields}".rstrip()


def get_logger(name: str) -> logging.Logger:
    """Return a logger configured once for the whole ``insightpilot`` namespace.

    Pass context as ``extra={...}``; it is rendered as structured fields.
    """
    root = logging.getLogger("insightpilot")
    if not root.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(_StructuredFormatter(os.getenv("INSIGHTPILOT_LOG_JSON") == "1"))
        root.addHandler(handler)
        root.setLevel(os.getenv("INSIGHTPILOT_LOG_LEVEL", "INFO").upper())
        root.propagate = False
    return logging.getLogger(name if name.startswith("insightpilot") else f"insightpilot.{name}")
