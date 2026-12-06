"""Supported LLM providers. Selection and keys come from environment variables (or a
bring-your-own-key override from the UI); nothing is hard-wired to one vendor."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class ProviderSpec:
    """Static description of a provider."""

    name: str
    label: str
    default_model: str | None
    key_env: str | None
    model_env: str
    base_env: str | None = None
    free_tier: bool = True
    signup_url: str = ""


@dataclass(frozen=True)
class ProviderConfig:
    """A provider ready to call: resolved model, key and base URL."""

    name: str
    model: str
    api_key: str | None = None
    api_base: str | None = None


PROVIDERS: dict[str, ProviderSpec] = {
    "gemini": ProviderSpec(
        "gemini", "Google Gemini", "gemini/gemini-2.5-flash", "GEMINI_API_KEY", "GEMINI_MODEL",
        signup_url="https://aistudio.google.com/apikey",
    ),
    "groq": ProviderSpec(
        "groq", "Groq", "groq/llama-3.3-70b-versatile", "GROQ_API_KEY", "GROQ_MODEL",
        signup_url="https://console.groq.com/keys",
    ),
    "openrouter": ProviderSpec(
        "openrouter", "OpenRouter (free models)",
        "openrouter/meta-llama/llama-3.3-70b-instruct:free", "OPENROUTER_API_KEY",
        "OPENROUTER_MODEL", signup_url="https://openrouter.ai/keys",
    ),
    "ollama": ProviderSpec(
        "ollama", "Ollama (local)", "ollama/qwen2.5-coder:7b", None, "OLLAMA_MODEL",
        base_env="OLLAMA_API_BASE", signup_url="https://ollama.com/download",
    ),
    "anthropic": ProviderSpec(
        "anthropic", "Anthropic (paid, optional)", None, "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL",
        free_tier=False, signup_url="https://console.anthropic.com/",
    ),
}  # fmt: skip

DEFAULT_ORDER = ["gemini", "groq", "openrouter", "ollama"]


def resolve_providers(
    env: Mapping[str, str] | None = None, byok: Mapping[str, str] | None = None
) -> list[ProviderConfig]:
    """Providers that are usable now, in preference order.

    Order comes from ``LLM_PROVIDERS`` (comma-separated). A provider is usable when its key is
    set (or, for Ollama, when ``OLLAMA_API_BASE`` is set) and a model is known. ``byok`` maps a
    provider name to a key typed into the UI; it takes priority and goes first.
    """
    env = os.environ if env is None else env
    order = [p.strip() for p in env.get("LLM_PROVIDERS", ",".join(DEFAULT_ORDER)).split(",")]
    byok = dict(byok or {})
    order = [*byok, *[p for p in order if p not in byok]]
    out: list[ProviderConfig] = []
    for name in order:
        spec = PROVIDERS.get(name)
        if spec is None:
            continue
        model = env.get(spec.model_env) or spec.default_model
        key = byok.get(name) or (env.get(spec.key_env) if spec.key_env else None)
        base = env.get(spec.base_env) if spec.base_env else None
        usable = bool(base) if spec.key_env is None else bool(key)
        if usable and model:
            out.append(ProviderConfig(name=name, model=model, api_key=key or None, api_base=base))
    return out
