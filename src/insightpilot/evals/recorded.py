"""Replay recorded LLM responses keyed by a hash of the exact prompt messages.

Used to score a model that was run outside the app (for example a coding agent answering
the exported prompts) through exactly the same validation/execution/scoring pipeline."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from insightpilot.llm.client import Messages


def messages_hash(messages: Messages) -> str:
    """Stable short hash of a message list."""
    payload = json.dumps(messages, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


class RecordedCompletion:
    """A ``completion_fn`` for :class:`LLMClient` that returns recorded replies."""

    def __init__(self, responses: dict[str, str]) -> None:
        self.responses = responses
        self.pending: dict[str, Messages] = {}

    @classmethod
    def from_file(cls, path: Path) -> RecordedCompletion:
        """Load ``{"<messages hash>": "<reply text>", ...}`` (missing file = no replies yet)."""
        return cls(json.loads(path.read_text()) if path.exists() else {})

    def write_pending(self, path: Path) -> int:
        """Write prompts that had no recorded reply as JSONL (hash + messages)."""
        with path.open("w") as fh:
            for key, messages in self.pending.items():
                fh.write(json.dumps({"hash": key, "messages": messages}, ensure_ascii=False) + "\n")
        return len(self.pending)

    def __call__(self, *, messages: Messages, **_: Any) -> Any:
        key = messages_hash(messages)
        if key not in self.responses:
            self.pending[key] = messages
            raise KeyError(f"no recorded response for prompt {key}")
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.responses[key]))]
        )
