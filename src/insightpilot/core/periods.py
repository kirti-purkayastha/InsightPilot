"""Human labels for time periods, so a quarterly value never reads like a single month."""

from __future__ import annotations

import pandas as pd


def infer_freq(ds: pd.Series) -> str:
    """``QS`` for quarter-start dates about 3 months apart, ``MS`` for month starts, else ``D``."""
    ds = pd.to_datetime(pd.Series(ds)).dropna()
    if ds.empty or not bool((ds.dt.day == 1).all()):
        return "D"
    if len(ds) > 1 and bool(ds.dt.month.isin([1, 4, 7, 10]).all()):
        gap = float(ds.sort_values().diff().dt.days.median())
        if gap > 80:
            return "QS"
    return "MS"


def period_label(ds: object, freq: str) -> str:
    """``Jan–Mar 2025`` for quarters, ``Jan 2025`` for months, ``06 Jan 2025`` otherwise."""
    ts = pd.Timestamp(str(ds))
    if freq.startswith("Q"):
        end = ts + pd.DateOffset(months=2)
        return f"{ts:%b}–{end:%b %Y}" if ts.year == end.year else f"{ts:%b %Y}–{end:%b %Y}"
    if freq.startswith("M"):
        return f"{ts:%b %Y}"
    return f"{ts:%d %b %Y}"
