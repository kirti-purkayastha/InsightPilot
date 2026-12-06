"""Population rates with exact confidence intervals, and rate-ratio significance tests.

* Rate CI: exact (Garwood) Poisson interval for the event count, divided by the population.
* Comparisons: the conditional exact test for two Poisson rates. Given ``k1`` events in
  population ``n1`` and ``k2`` in ``n2``, under equal rates ``k1 | k1 + k2`` is
  Binomial(k1 + k2, n1 / (n1 + n2)). The rate-ratio CI comes from the exact (Clopper-Pearson)
  interval for that binomial proportion.
* Multiple comparisons: p-values are Holm-adjusted within each family (one period, one
  subset, one kind of comparison).

Caveats a reader must see (the app and docs repeat them): with large counts almost any
difference is "significant", so read the rate ratio and its interval, not just p; and real
service counts are usually over-dispersed relative to Poisson, so these intervals are a lower
bound on the true uncertainty.
"""

from __future__ import annotations

import itertools
from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from insightpilot.core.config import RateTarget

ESTIMATE_COLUMNS = [
    "target_id", "subset", "period", "group_name", "events", "population", "rate",
    "rate_lo", "rate_hi", "is_reference",
]  # fmt: skip
TEST_COLUMNS = [
    "target_id", "subset", "comparison", "period", "group_name", "compare_to", "events",
    "population", "rate", "compare_events", "compare_population", "compare_rate", "rate_ratio",
    "rr_lo", "rr_hi", "p_value", "p_adjusted", "significant", "explanation",
]  # fmt: skip


def poisson_ci(k: float, level: float = 0.95) -> tuple[float, float]:
    """Exact (Garwood) confidence interval for a Poisson count ``k``."""
    a = 1 - level
    lo = 0.0 if k <= 0 else float(stats.chi2.ppf(a / 2, 2 * k) / 2)
    hi = float(stats.chi2.ppf(1 - a / 2, 2 * k + 2) / 2)
    return lo, hi


def rate_ratio_test(
    k1: int, n1: float, k2: int, n2: float, level: float = 0.95
) -> tuple[float, float, float, float]:
    """Rate ratio (group 1 / group 2), its exact CI and the two-sided conditional p-value."""
    if n1 <= 0 or n2 <= 0:
        raise ValueError("populations must be positive")
    m = int(k1 + k2)
    if m == 0:
        return float("nan"), float("nan"), float("nan"), 1.0
    p0 = n1 / (n1 + n2)
    res = stats.binomtest(int(k1), m, p0)
    ci = res.proportion_ci(confidence_level=level, method="exact")
    scale = n2 / n1
    rr = (k1 / n1) / (k2 / n2) if k2 > 0 else float("inf")
    return rr, _odds(ci.low) * scale, _odds(ci.high) * scale, float(res.pvalue)


def _odds(p: float) -> float:
    return p / (1 - p) if p < 1 else float("inf")


def holm(p: np.ndarray) -> np.ndarray:
    """Holm step-down adjusted p-values (controls the family-wise error rate)."""
    p = np.asarray(p, dtype=float)
    n = len(p)
    if n == 0:
        return p
    order = np.argsort(p)
    adjusted = np.empty(n)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (n - rank) * p[i]))
        adjusted[i] = running
    return adjusted


def _fmt_rate(v: float) -> str:
    return f"{v:,.1f}" if v >= 10 else f"{v:,.2f}"


def _fmt_p(p: float) -> str:
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"


def _explain(row: Mapping[Any, Any], target: RateTarget, with_subset: bool = False) -> str:
    pct = round(target.confidence * 100)
    verdict = "a significant difference" if row["significant"] else "no significant difference"
    who = f"{row['group_name']} ({row['subset']})" if with_subset else str(row["group_name"])
    return (
        f"{who} {row['period']}: {_fmt_rate(row['rate'])} {target.unit} vs "
        f"{_fmt_rate(row['compare_rate'])} for {row['compare_to']} "
        f"(rate ratio {row['rate_ratio']:.2f}, {pct}% CI {row['rr_lo']:.2f}–{row['rr_hi']:.2f}; "
        f"Holm-adjusted {_fmt_p(row['p_adjusted'])}): {verdict}."
    )


def _prepare(target: RateTarget, frame: pd.DataFrame) -> pd.DataFrame:
    missing = {"period", "group_name", "events", "population"} - set(frame.columns)
    if missing:
        raise ValueError(
            f"{target.id}: rate SQL must return period, group_name, events, population "
            f"(missing {sorted(missing)})"
        )
    df = frame.copy()
    if "subset" not in df.columns:
        df["subset"] = "All"
    df = df.dropna(subset=["events", "population"])
    df = df[df["population"] > 0]
    df["period"] = df["period"].astype(str)
    df["group_name"] = df["group_name"].astype(str)
    df["subset"] = df["subset"].astype(str)
    df["events"] = df["events"].astype("int64")
    df["population"] = df["population"].astype(float)
    return df


def rate_estimates(target: RateTarget, frame: pd.DataFrame) -> pd.DataFrame:
    """One row per subset, period and group: rate with its exact CI."""
    df = _prepare(target, frame)
    if df.empty:
        return pd.DataFrame(columns=ESTIMATE_COLUMNS)
    cis = [poisson_ci(k, target.confidence) for k in df["events"]]
    per = target.per / df["population"]
    df["rate"] = df["events"] * per
    df["rate_lo"] = [lo for lo, _ in cis] * per
    df["rate_hi"] = [hi for _, hi in cis] * per
    df["is_reference"] = df["group_name"] == target.reference_group
    df["target_id"] = target.id
    return df[ESTIMATE_COLUMNS].reset_index(drop=True)


def _test_row(
    target: RateTarget,
    *,
    subset: str,
    comparison: str,
    period: str,
    group: str,
    compare_to: str,
    k1: int,
    n1: float,
    k2: int,
    n2: float,
) -> dict[str, Any]:
    rr, lo, hi, p = rate_ratio_test(k1, n1, k2, n2, target.confidence)
    return {
        "target_id": target.id,
        "subset": subset,
        "comparison": comparison,
        "period": period,
        "group_name": group,
        "compare_to": compare_to,
        "events": k1,
        "population": n1,
        "rate": k1 / n1 * target.per,
        "compare_events": k2,
        "compare_population": n2,
        "compare_rate": k2 / n2 * target.per,
        "rate_ratio": rr,
        "rr_lo": lo,
        "rr_hi": hi,
        "p_value": p,
    }


def rate_tests(target: RateTarget, frame: pd.DataFrame) -> pd.DataFrame:
    """Each group vs the rest of the reference group, and vs its own previous period."""
    df = _prepare(target, frame)
    rows: list[dict[str, Any]] = []
    periods = sorted(df["period"].unique())
    for (subset, period), part in df.groupby(["subset", "period"], sort=True):
        ref = part[part["group_name"] == target.reference_group]
        if ref.empty:
            continue
        k_ref, n_ref = int(ref["events"].iloc[0]), float(ref["population"].iloc[0])
        for _, g in part[part["group_name"] != target.reference_group].iterrows():
            k2, n2 = k_ref - int(g["events"]), n_ref - float(g["population"])
            if n2 <= 0 or k2 < 0:
                continue
            rows.append(
                _test_row(
                    target,
                    subset=str(subset),
                    comparison="vs_rest",
                    period=str(period),
                    group=str(g["group_name"]),
                    compare_to=target.rest_label,
                    k1=int(g["events"]),
                    n1=float(g["population"]),
                    k2=k2,
                    n2=n2,
                )
            )
    for (subset, group), part in df.groupby(["subset", "group_name"], sort=True):
        by_period = part.set_index("period")
        for prev, cur in itertools.pairwise(periods):
            if prev not in by_period.index or cur not in by_period.index:
                continue
            a, b = by_period.loc[cur], by_period.loc[prev]
            rows.append(
                _test_row(
                    target,
                    subset=str(subset),
                    comparison="vs_previous",
                    period=cur,
                    group=str(group),
                    compare_to=f"{group} {prev}",
                    k1=int(a["events"]),
                    n1=float(a["population"]),
                    k2=int(b["events"]),
                    n2=float(b["population"]),
                )
            )
    if not rows:
        return pd.DataFrame(columns=TEST_COLUMNS)
    out = pd.DataFrame(rows)
    out["p_adjusted"] = out.groupby(["comparison", "subset", "period"])["p_value"].transform(
        lambda s: holm(s.to_numpy())
    )
    out["significant"] = out["p_adjusted"] < (1 - target.confidence)
    with_subset = out["subset"].nunique() > 1
    out["explanation"] = [_explain(r, target, with_subset) for r in out.to_dict("records")]
    return out[TEST_COLUMNS]
