"""Shared app plumbing: cached services, sidebar, page chrome and friendly errors.

All heavy work happened offline in the pipeline; the app only reads artifacts."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, TypeVar

import pandas as pd
import streamlit as st

from insightpilot.core.appdb import ArtifactsMissingError
from insightpilot.core.paths import project_root
from insightpilot.core.registry import get_domain, list_domains
from insightpilot.llm.cache import ResponseCache
from insightpilot.llm.client import LLMClient
from insightpilot.llm.providers import DEFAULT_ORDER, PROVIDERS
from insightpilot.ui.service import DomainService, KpiValue

T = TypeVar("T")
DEFAULT_DOMAIN = os.environ.get("INSIGHTPILOT_DEFAULT_DOMAIN", "drug_shortages")


@st.cache_resource(show_spinner="Opening the data…")
def service(domain: str) -> DomainService:
    """One read-only connection per domain per server process."""
    return DomainService(get_domain(domain))


@st.cache_data(show_spinner=False, ttl=3600)
def cached_kpis(domain: str, ids: tuple[str, ...] | None = None) -> list[KpiValue]:
    return service(domain).kpis(list(ids) if ids else None)


@st.cache_data(show_spinner=False, ttl=3600)
def cached_query(domain: str, sql: str) -> pd.DataFrame:
    return service(domain).query(sql)


@st.cache_resource(show_spinner=False)
def llm_cache() -> ResponseCache:
    path = project_root() / ".cache" / "llm_responses.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    return ResponseCache(path)


def llm_client() -> LLMClient:
    """Providers from the environment plus any key typed in the sidebar (session only)."""
    byok = {}
    if st.session_state.get("byok_key"):
        byok[st.session_state["byok_provider"]] = st.session_state["byok_key"]
    return LLMClient.from_env(byok=byok, cache=llm_cache())


def current_domain() -> str:
    return str(st.session_state.get("domain", DEFAULT_DOMAIN))


def sidebar() -> str:
    """Domain switcher, model key field and provenance. Returns the selected domain."""
    domains = list_domains()
    if st.session_state.get("domain") not in domains:
        st.session_state["domain"] = DEFAULT_DOMAIN if DEFAULT_DOMAIN in domains else domains[0]
    with st.sidebar:
        st.selectbox(
            "Domain",
            domains,
            key="domain",
            format_func=lambda d: get_domain(d).config.title,
            help="Each domain is a folder under domains/: config, ingest script and documents.",
        )
        cfg = get_domain(current_domain()).config
        st.caption(cfg.tagline)
        try:
            meta = service(current_domain()).meta()
            as_of = pd.Timestamp(meta["data_as_of"]).strftime("%d %b %Y")
            st.caption(f"Data as of **{as_of}** · built {meta['built_at']:%Y-%m-%d}")
            if meta.get("mode") == "sample":
                st.warning(
                    "Built from the bundled **sample** (a small real subset), not the "
                    "full dataset.",
                    icon="🧪",
                )
        except ArtifactsMissingError:
            pass
        with st.expander("AI model (optional)", expanded=False):
            llm = llm_client()
            if llm.available:
                st.success(f"Using {llm.providers[0].name} ({llm.providers[0].model})", icon="✅")
            else:
                st.info(
                    "No model configured. Dashboards, forecasts and the brief work without one."
                )
            st.selectbox(
                "Provider",
                DEFAULT_ORDER,
                key="byok_provider",
                format_func=lambda p: PROVIDERS[p].label,
            )
            st.text_input(
                "API key",
                type="password",
                key="byok_key",
                help="Kept only in this browser session; never written to disk or logs. "
                "Free keys: Gemini (aistudio.google.com), Groq (console.groq.com), "
                "OpenRouter (openrouter.ai).",
            )
        st.caption(" ".join(cfg.attribution.split()))
    return current_domain()


def page_header(title: str, subtitle: str | None = None) -> None:
    st.title(title)
    if subtitle:
        st.caption(subtitle)


@contextmanager
def friendly_errors(what: str) -> Iterator[None]:
    """Turn failures into a readable message instead of a stack trace."""
    try:
        yield
    except ArtifactsMissingError:
        st.warning(
            "This domain has no published data yet. Build it with "
            f"`make all DOMAIN={current_domain()}` (or `insightpilot run-all {current_domain()} "
            "--sample` for the bundled sample).",
            icon="📦",
        )
    except Exception as exc:  # last-resort guard for the UI
        st.error(f"Could not load {what}: {type(exc).__name__}: {str(exc)[:300]}", icon="⚠️")


def guarded(what: str, fn: Callable[[], T]) -> T | None:
    with friendly_errors(what):
        return fn()
    return None


def kpi_row(kpis: list[KpiValue], per_row: int = 3) -> None:
    for start in range(0, len(kpis), per_row):
        cols = st.columns(per_row)
        for col, k in zip(cols, kpis[start : start + per_row], strict=False):
            label = k.spec.label + (f" · {k.as_of}" if k.as_of else "")
            col.metric(
                label,
                k.value,
                delta=f"{k.delta} {k.spec.delta_label}".strip() if k.delta else None,
                delta_color=k.delta_color,  # type: ignore[arg-type]
                help=k.spec.help or None,
                border=True,
            )


def download_csv(frame: pd.DataFrame, name: str, key: Any = None) -> None:
    st.download_button(
        "Download CSV", frame.to_csv(index=False).encode(), f"{name}.csv", "text/csv", key=key
    )
