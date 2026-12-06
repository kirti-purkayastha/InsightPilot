"""LLM provider resolution, fallback and caching (no network: completion is mocked)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from insightpilot.llm.cache import ResponseCache, cache_key
from insightpilot.llm.client import LLMClient, LLMError, NoLLMConfiguredError
from insightpilot.llm.providers import ProviderConfig, resolve_providers


def reply(text: str) -> Any:
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


def test_no_keys_means_no_providers() -> None:
    assert resolve_providers(env={}) == []
    with pytest.raises(NoLLMConfiguredError):
        LLMClient([]).complete([{"role": "user", "content": "hi"}])


def test_resolution_order_and_byok() -> None:
    env = {"GROQ_API_KEY": "g", "GEMINI_API_KEY": "m", "LLM_PROVIDERS": "groq,gemini"}
    assert [p.name for p in resolve_providers(env=env)] == ["groq", "gemini"]
    byok = resolve_providers(env=env, byok={"openrouter": "k"})
    assert byok[0].name == "openrouter" and byok[0].api_key == "k"
    ollama = resolve_providers(env={"OLLAMA_API_BASE": "http://localhost:11434"})
    assert ollama[0].name == "ollama" and ollama[0].api_key is None


def test_fallback_to_next_provider_and_cache(tmp_path: Path) -> None:
    calls: list[str] = []

    def fake(**kwargs: Any) -> Any:
        calls.append(kwargs["model"])
        if kwargs["model"] == "a/1":
            raise RuntimeError("rate limited")
        return reply("hello")

    providers = [ProviderConfig("a", "a/1", "k", None), ProviderConfig("b", "b/1", "k", None)]
    cache = ResponseCache(tmp_path / "c.sqlite")
    client = LLMClient(providers, cache=cache, completion_fn=fake)
    msgs = [{"role": "user", "content": "hi"}]
    first = client.complete(msgs)
    assert (first.text, first.provider, first.cached) == ("hello", "b", False)
    second = client.complete(msgs)
    assert second.cached and second.text == "hello"
    assert calls == ["a/1", "b/1", "a/1"]  # a retried (not cached), b served from cache


def test_all_fail_raises() -> None:
    def boom(**_: Any) -> Any:
        raise RuntimeError("down")

    with pytest.raises(LLMError, match="All LLM providers failed"):
        LLMClient([ProviderConfig("a", "a/1", "k", None)], completion_fn=boom).complete([])


def test_empty_reply_is_failure() -> None:
    client = LLMClient([ProviderConfig("a", "a/1", "k", None)], completion_fn=lambda **_: reply(""))
    with pytest.raises(LLMError):
        client.complete([{"role": "user", "content": "x"}])


def test_cache_key_is_stable() -> None:
    m = [{"role": "user", "content": "x"}]
    assert cache_key("m", m, {"t": 0}) == cache_key("m", list(m), {"t": 0})
    assert cache_key("m", m, {"t": 0}) != cache_key("m2", m, {"t": 0})
