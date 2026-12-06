"""Statistical process control: XmR (individuals and moving range) charts with run rules.

Why XmR: healthcare counts are usually over-dispersed relative to Poisson, so c- and u-chart
limits (which assume Poisson variation) are too narrow and flag ordinary variation. XmR limits
come from the observed point-to-point variation instead.

Limits: centre line = mean of the baseline points; sigma = mean moving range / 1.128;
limits = centre +/- 3 sigma (2.66 x mean moving range).

Signals (the special-cause rules commonly used in healthcare improvement, e.g. Provost &
Murray, *The Health Care Data Guide*, 2011):

1. ``outside``: a point beyond a control limit.
2. ``shift``: 8 or more consecutive points on the same side of the centre line.
3. ``trend``: 6 or more consecutive points all increasing or all decreasing.
4. ``two_of_three``: 2 of 3 consecutive points beyond 2 sigma on the same side.
5. ``hugging``: 15 or more consecutive points within 1 sigma of the centre (limits too wide,
   often a sign of mixed processes).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from insightpilot.core.config import SpcTarget
from insightpilot.core.logging import get_logger
from insightpilot.core.periods import infer_freq, period_label

log = get_logger(__name__)

D2 = 1.128  # bias correction for moving ranges of span 2
SHIFT_RUN = 8
TREND_RUN = 6
HUGGING_RUN = 15
MIN_BASELINE = 8
RULE_TEXT = {
    "outside": "beyond a control limit",
    "shift": f"{SHIFT_RUN}+ points in a row on one side of the centre line",
    "trend": f"{TREND_RUN}+ points in a row all rising or all falling",
    "two_of_three": "2 of 3 points in a row beyond 2 sigma on the same side",
    "hugging": f"{HUGGING_RUN}+ points in a row within 1 sigma of the centre",
}
COLUMNS = [
    "target_id", "series_id", "ds", "y", "centre", "lcl", "ucl", "sigma", "moving_range",
    "in_baseline", "tested", "signal", "rules", "explanation",
]  # fmt: skip


@dataclass(frozen=True)
class Limits:
    """XmR control limits."""

    centre: float
    sigma: float
    lcl: float
    ucl: float
    n_baseline: int


def xmr_limits(baseline: np.ndarray, non_negative: bool = True) -> Limits:
    """Centre line and 3-sigma limits from baseline points (sigma from the mean moving range)."""
    y = np.asarray(baseline, dtype=float)
    y = y[np.isfinite(y)]
    if len(y) < 2:
        raise ValueError("XmR limits need at least 2 baseline points")
    centre = float(np.mean(y))
    sigma = float(np.mean(np.abs(np.diff(y)))) / D2
    lcl = centre - 3 * sigma
    return Limits(centre, sigma, max(lcl, 0.0) if non_negative else lcl, centre + 3 * sigma, len(y))


def _runs(flags: np.ndarray, min_len: int) -> np.ndarray:
    """Mark every element of each run of True values that is at least ``min_len`` long."""
    out = np.zeros(len(flags), dtype=bool)
    start = None
    for i, f in enumerate([*flags, False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            if i - start >= min_len:
                out[start:i] = True
            start = None
    return out


def _trend(y: np.ndarray, min_len: int) -> np.ndarray:
    """Points in runs of ``min_len``+ strictly rising or falling values (ties end a run)."""
    out = np.zeros(len(y), dtype=bool)
    for sign in (1, -1):
        steps = np.sign(np.diff(y)) == sign
        # a run of k qualifying steps covers k+1 points
        marked = _runs(steps, min_len - 1)
        for i in np.flatnonzero(marked).tolist():
            out[i] = out[i + 1] = True
    return out


def _two_of_three(z: np.ndarray) -> np.ndarray:
    out = np.zeros(len(z), dtype=bool)
    for side in (1, -1):
        beyond = side * z > 2
        for i in range(len(z) - 2):
            window = beyond[i : i + 3]
            if window.sum() >= 2:
                out[i : i + 3] |= window
    return out


def signal_rules(y: np.ndarray, limits: Limits) -> list[list[str]]:
    """The rules each point triggers (empty list when none)."""
    y = np.asarray(y, dtype=float)
    z = (y - limits.centre) / limits.sigma if limits.sigma > 0 else np.zeros(len(y))
    hug = _runs(np.abs(z) < 1, HUGGING_RUN) if limits.sigma > 0 else np.zeros(len(y), bool)
    rules = {
        "outside": (y > limits.ucl) | (y < limits.lcl),
        "shift": _runs(y > limits.centre, SHIFT_RUN) | _runs(y < limits.centre, SHIFT_RUN),
        "trend": _trend(y, TREND_RUN),
        "two_of_three": _two_of_three(z),
        "hugging": hug,
    }
    return [[name for name, hit in rules.items() if hit[i]] for i in range(len(y))]


def _direction(y: float, centre: float, higher_is_better: bool | None) -> str:
    if higher_is_better is None:
        return "above" if y > centre else "below"
    good = (y > centre) == higher_is_better
    return ("above" if y > centre else "below") + (" (favourable)" if good else " (unfavourable)")


def _fmt(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.2f}"


def spc_series(target: SpcTarget, series_id: str, frame: pd.DataFrame) -> pd.DataFrame:
    """XmR chart for one series: limits from the baseline window, signals after it."""
    df = frame[["ds", "y"]].dropna().copy()
    df["ds"] = pd.to_datetime(df["ds"])
    df = df.sort_values("ds").drop_duplicates("ds", keep="last").reset_index(drop=True)
    start = pd.Timestamp(target.baseline_start) if target.baseline_start else df["ds"].min()
    tested = (df["ds"] >= start).to_numpy()
    base_idx = np.flatnonzero(tested)[: target.baseline_points]
    if len(base_idx) < MIN_BASELINE:
        log.info("spc baseline too short", extra={"target": target.id, "series": series_id})
        return pd.DataFrame(columns=COLUMNS)
    y = df["y"].to_numpy(dtype=float)
    limits = xmr_limits(y[base_idx], target.non_negative)
    rules: list[list[str]] = [[] for _ in range(len(df))]
    tested_idx = np.flatnonzero(tested)
    for i, r in zip(tested_idx, signal_rules(y[tested_idx], limits), strict=True):
        rules[i] = r
    in_baseline = np.zeros(len(df), dtype=bool)
    in_baseline[base_idx] = True
    freq = infer_freq(df["ds"])
    explanations = []
    for ds, value, r in zip(df["ds"], y, rules, strict=True):
        if not r:
            explanations.append("")
            continue
        side = _direction(value, limits.centre, target.higher_is_better)
        explanations.append(
            f"{series_id}, {period_label(ds, freq)}: {_fmt(value)} is {side} the centre line "
            f"({_fmt(limits.centre)}); special cause: " + "; ".join(RULE_TEXT[x] for x in r) + "."
        )
    return pd.DataFrame(
        {
            "target_id": target.id,
            "series_id": series_id,
            "ds": df["ds"],
            "y": y,
            "centre": limits.centre,
            "lcl": limits.lcl,
            "ucl": limits.ucl,
            "sigma": limits.sigma,
            "moving_range": np.r_[np.nan, np.abs(np.diff(y))],
            "in_baseline": in_baseline,
            "tested": tested,
            "signal": [bool(r) for r in rules],
            "rules": [",".join(r) for r in rules],
            "explanation": explanations,
        }
    )[COLUMNS]


def run_spc(target: SpcTarget, frame: pd.DataFrame) -> pd.DataFrame:
    """XmR charts for every series the target's SQL returns."""
    missing = {"series_id", "ds", "y"} - set(frame.columns)
    if missing:
        raise ValueError(f"{target.id}: SPC SQL must return series_id, ds, y (missing {missing})")
    parts = [
        spc_series(target, str(sid), group) for sid, group in frame.groupby("series_id", sort=False)
    ]
    parts = [p for p in parts if not p.empty]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=COLUMNS)
