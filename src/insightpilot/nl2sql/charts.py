"""Pick a sensible chart for a query result, or none. Pure function of the frame's shape."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from pandas.api import types as ptypes


@dataclass(frozen=True)
class ChartChoice:
    """Chart kind plus the columns to use."""

    kind: str  # "line" | "bar"
    x: str
    y: str
    color: str | None = None


def _is_year(series: pd.Series) -> bool:
    """Integer column whose values all look like calendar years (e.g. ``year(month)``)."""
    if not ptypes.is_integer_dtype(series) and not ptypes.is_float_dtype(series):
        return False
    values = series.dropna()
    return bool(len(values)) and bool(((values % 1 == 0) & values.between(1900, 2100)).all())


def _is_temporal(series: pd.Series) -> bool:
    return bool(ptypes.is_datetime64_any_dtype(series)) or (
        series.dtype == object
        and len(series) > 0
        and all(hasattr(v, "year") for v in series.dropna())
    )


def choose_chart(frame: pd.DataFrame) -> ChartChoice | None:
    """Line for one time column + a number (optionally split by one category, few series);
    horizontal-bar style for category + number; otherwise no chart (show the table)."""
    if frame.empty or len(frame) < 2 or frame.shape[1] < 2:
        return None
    numeric = [
        c
        for c in frame.columns
        if ptypes.is_numeric_dtype(frame[c]) and not ptypes.is_bool_dtype(frame[c])
    ]
    temporal = [c for c in frame.columns if _is_temporal(frame[c])]
    first = frame.columns[0]
    if not temporal and first in numeric and len(numeric) > 1 and _is_year(frame[first]):
        temporal, numeric = [first], [c for c in numeric if c != first]
    text = [c for c in frame.columns if c not in numeric and c not in temporal]
    if not numeric:
        return None
    y = numeric[0]
    if temporal:
        x = temporal[0]
        if len(text) == 1 and frame[text[0]].nunique() <= 8:
            return ChartChoice("line", x, y, text[0])
        if not text:
            return ChartChoice("line", x, y)
        return None
    if text and len(frame) <= 30:
        return ChartChoice("bar", text[0], y)
    return None
