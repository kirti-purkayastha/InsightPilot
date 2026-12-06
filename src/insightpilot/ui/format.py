"""Number formatting for KPI tiles, tables and the brief."""

from __future__ import annotations

import math
from typing import Any

UNIT_SUFFIX = {"pct": "%", "rate": "%", "pp": " pp", "bp": " bp"}


def _is_missing(value: Any) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


def format_value(value: Any, fmt: str) -> str:
    """Render ``value`` in the KPI format (int, float, pct, pp, bp, rate, fx, text)."""
    if _is_missing(value):
        return "—"
    if fmt == "text":
        return str(value)
    x = float(value)
    if fmt == "int":
        return f"{x:,.0f}"
    if fmt == "fx":
        return f"{x:.4f}"
    if fmt == "bp":
        return f"{x:,.0f} bp"
    if fmt in ("pct", "pp"):
        return f"{x:.1f}{UNIT_SUFFIX[fmt]}"
    if fmt == "rate":
        return f"{x:.2f}%"
    return f"{x:,.2f}"


def format_delta(delta: Any, fmt: str | None) -> str | None:
    """Signed delta string, or None when there is nothing to show."""
    if fmt is None or _is_missing(delta):
        return None
    x = float(delta)
    sign = (
        "+" if x > 0 else ("-" if x < 0 else "±")
    )  # ASCII minus: Streamlit reads it for the arrow
    mag = abs(x)
    if fmt == "pct":
        return f"{sign}{mag:.1f}%"
    if fmt == "pp":
        return f"{sign}{mag:.2f} pp"
    if fmt == "bp":
        return f"{sign}{mag:,.0f} bp"
    if fmt == "int":
        return f"{sign}{mag:,.0f}"
    return f"{sign}{mag:,.2f}"


def delta_color(higher_is_better: bool | None) -> str:
    """Streamlit ``delta_color``: whether an increase is good, bad or neither."""
    if higher_is_better is None:
        return "off"
    return "normal" if higher_is_better else "inverse"
