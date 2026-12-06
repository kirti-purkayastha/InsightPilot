"""LLM client: tries providers in order, caches responses, never raises vendor errors raw."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from insightpilot.core.logging import get_logger
from insightpilot.llm.cache import ResponseCache, cache_key
from insightpilot.llm.providers import ProviderConfig, resolve_providers

log = get_logger(__name__)
Messages = list[dict[str, str]]
CompletionFn = Callable[..., Any]


class LLMError(RuntimeError):
    """All providers failed."""


class NoLLMConfiguredError(LLMError):
    """No provider has a key (the app falls back to no-LLM features)."""


@dataclass
class LLMResponse:
    """A completion and where it came from."""

    text: str
    provider: str
    model: str
    cached: bool
    latency_s: float


def _litellm_completion(**kwargs: Any) -> Any:
    import litellm

    litellm.suppress_debug_info = True
    return litellm.completion(**kwargs)


class LLMClient:
    """Call the first working provider; on failure fall back to the next."""

    def __init__(
        self,
        providers: list[ProviderConfig],
        cache: ResponseCache | None = None,
        completion_fn: CompletionFn | None = None,
        timeout_s: float = 60.0,
    ) -> None:
        self.providers = providers
        self.cache = cache
        self._completion = completion_fn or _litellm_completion
        self.timeout_s = timeout_s

    @classmethod
    def from_env(
        cls, byok: dict[str, str] | None = None, cache: ResponseCache | None = None
    ) -> LLMClient:
        """Client for the providers configured in the environment (plus UI keys)."""
        return cls(resolve_providers(byok=byok), cache=cache)

    @property
    def available(self) -> bool:
        """True if at least one provider is configured."""
        return bool(self.providers)

    def complete(
        self, messages: Messages, *, temperature: float = 0.0, max_tokens: int = 1200
    ) -> LLMResponse:
        """Return the first successful completion across providers."""
        if not self.providers:
            raise NoLLMConfiguredError(
                "No LLM provider configured. Add a free key (Gemini, Groq or OpenRouter) in "
                ".env or the sidebar, or run Ollama locally."
            )
        params = {"temperature": temperature, "max_tokens": max_tokens}
        errors: list[str] = []
        for provider in self.providers:
            key = cache_key(provider.model, messages, params)
            if self.cache is not None and (hit := self.cache.get(key)) is not None:
                return LLMResponse(hit, provider.name, provider.model, True, 0.0)
            start = time.perf_counter()
            try:
                resp = self._completion(
                    model=provider.model,
                    messages=messages,
                    api_key=provider.api_key,
                    api_base=provider.api_base,
                    timeout=self.timeout_s,
                    **params,
                )
                text = str(resp.choices[0].message.content or "").strip()
                if not text:
                    raise LLMError("empty response")
            except Exception as exc:  # vendor SDKs raise many types; log and fall back
                errors.append(f"{provider.name}: {type(exc).__name__}: {str(exc)[:200]}")
                log.warning(
                    "llm provider failed",
                    extra={"provider": provider.name, "error": str(exc)[:200]},
                )
                continue
            if self.cache is not None:
                self.cache.set(key, text)
            latency = time.perf_counter() - start
            log.info(
                "llm completion", extra={"provider": provider.name, "latency_s": round(latency, 2)}
            )
            return LLMResponse(text, provider.name, provider.model, False, latency)
        raise LLMError("All LLM providers failed: " + " | ".join(errors))
