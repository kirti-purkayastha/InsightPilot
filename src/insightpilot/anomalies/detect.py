"""STL-residual and robust z-score anomaly detection.

Both methods score points with a *robust* z-score, ``(r - median) / (1.4826 * MAD)``, so a few
extreme values cannot inflate the spread they are measured against.

For STL, robust fitting down-weights a few points and fits the rest almost exactly, so the MAD of
the residuals alone underestimates the noise and flags ordinary wiggles. The scale is therefore
the larger of the residual MAD and the MAD of seasonal differences ``(y_t - y_{t-m}) / sqrt(2)``,
which does not depend on the fit.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from insightpilot.core.config import AnomalyTarget
from insightpilot.core.logging import get_logger
from insightpilot.core.periods import period_label

log = get_logger(__name__)
MAD_TO_SD = 1.4826
COLUMNS = [
    "target_id", "series_id", "ds", "y", "expected", "residual", "score", "direction",
    "is_recent", "explanation",
]  # fmt: skip


def robust_z(values: np.ndarray, reference: np.ndarray | None = None) -> np.ndarray:
    """Robust z-scores of ``values`` against ``reference`` (defaults to ``values``)."""
    ref = np.asarray(values if reference is None else reference, dtype=float)
    ref = ref[np.isfinite(ref)]
    med = np.median(ref)
    mad = np.median(np.abs(ref - med)) * MAD_TO_SD
    if mad == 0 or not np.isfinite(mad):
        mad = float(np.std(ref)) or 1.0
    return (np.asarray(values, dtype=float) - med) / mad


def stl_noise_scale(y: np.ndarray, residual: np.ndarray, period: int) -> float:
    """Robust noise scale for STL residuals (see module docstring)."""
    mad_resid = float(np.median(np.abs(residual - np.median(residual))))
    seasonal_diff = y[period:] - y[:-period]
    mad_diff = float(np.median(np.abs(seasonal_diff - np.median(seasonal_diff)))) / np.sqrt(2)
    floor = 0.01 * float(np.median(np.abs(y)))  # never finer than 1% of the typical level
    scale = max(mad_resid * MAD_TO_SD, mad_diff * MAD_TO_SD, floor)
    return scale if scale > 0 else float(np.std(residual)) or 1.0


def _fmt(value: float, unit: str) -> str:
    if unit == "log return":
        return f"{value * 100:+.2f}%"
    if abs(value) >= 100:
        return f"{value:,.0f}"
    return f"{value:,.2f}"


def _period_label(ds: pd.Timestamp, freq_hint: str) -> str:
    if freq_hint == "quarter":
        return period_label(ds, "QS")
    return ds.strftime("%b %Y") if freq_hint == "month" else ds.strftime("%Y-%m-%d")


def detect_series(target: AnomalyTarget, series_id: str, frame: pd.DataFrame) -> pd.DataFrame:
    """Score one series and return the points whose |score| exceeds the threshold."""
    df = frame[["ds", "y"]].dropna().sort_values("ds").reset_index(drop=True)
    df["ds"] = pd.to_datetime(df["ds"])
    if target.method == "stl":
        # Skip leading zeros: a product with no reports yet is absent, not anomalous.
        nonzero = np.flatnonzero(df["y"].to_numpy() != 0)
        df = df.iloc[nonzero[0] :].reset_index(drop=True) if len(nonzero) else df.iloc[0:0]
    if len(df) < target.min_points:
        log.info("series too short", extra={"target": target.id, "series": series_id, "n": len(df)})
        return pd.DataFrame(columns=COLUMNS)

    y = df["y"].to_numpy(dtype=float)
    if target.method == "stl":
        from statsmodels.tsa.seasonal import STL

        fit = STL(y, period=target.period, seasonal=13, robust=True).fit()
        expected = np.asarray(fit.trend) + np.asarray(fit.seasonal)
        residual = y - expected
        score = (residual - np.median(residual)) / stl_noise_scale(y, residual, target.period)
    else:  # robust_z on the value itself (e.g. daily returns), against a trailing window
        expected = np.full_like(y, np.nan)
        score = np.full_like(y, np.nan)
        window = target.min_points
        for i in range(window, len(y)):
            ref = y[i - window : i]
            expected[i] = float(np.median(ref))
            score[i] = robust_z(y[i : i + 1], ref)[0]
        residual = y - expected

    freq_hint = "month" if (df["ds"].dt.day == 1).all() else "day"
    if freq_hint == "month" and target.period == 4:
        freq_hint = "quarter"
    # STL burn-in: the first two seasons of a series (e.g. a product launch ramp) are context only.
    burn_in = 2 * target.period if target.method == "stl" else 0
    flagged = [i for i in np.where(np.abs(score) >= target.threshold)[0] if i >= burn_in]
    recent_cut = len(df) - target.lookback
    dates = pd.DatetimeIndex(df["ds"])
    rows = []
    for i in flagged:
        ds = dates[i]
        direction = "spike" if score[i] > 0 else "drop"
        rows.append(
            {
                "target_id": target.id,
                "series_id": series_id,
                "ds": ds.date(),
                "y": y[i],
                "expected": expected[i],
                "residual": residual[i],
                "score": round(float(score[i]), 2),
                "direction": direction,
                "is_recent": bool(i >= recent_cut),
                "explanation": _explain(
                    target, series_id, ds, y[i], expected[i], score[i], freq_hint
                ),
            }
        )
    return pd.DataFrame(rows, columns=COLUMNS)


def _explain(
    target: AnomalyTarget,
    series_id: str,
    ds: pd.Timestamp,
    y: float,
    expected: float,
    score: float,
    freq_hint: str,
) -> str:
    when = _period_label(ds, freq_hint)
    direction = "above" if score > 0 else "below"
    if target.method == "stl":
        pct = 100 * (y - expected) / expected if expected else float("nan")
        pct_txt = f" ({pct:+.0f}%)" if np.isfinite(pct) else ""
        return (
            f"{series_id} — {when}: {_fmt(y, target.unit)} vs about {_fmt(expected, target.unit)} "
            f"expected from trend and seasonality{pct_txt}; "
            f"{abs(score):.1f} robust SDs {direction} the usual deviation."
        )
    return (
        f"{series_id} — {when}: move of {_fmt(y, target.unit)}, {abs(score):.1f} robust SDs "
        f"{direction} the typical move over the previous {target.min_points} observations."
    )


def detect(target: AnomalyTarget, frame: pd.DataFrame) -> pd.DataFrame:
    """Run detection for every ``series_id`` returned by the target's SQL."""
    missing = {"series_id", "ds", "y"} - set(frame.columns)
    if missing:
        raise ValueError(f"Anomaly SQL must return series_id, ds, y (missing {sorted(missing)})")
    parts = [
        detect_series(target, str(sid), grp) for sid, grp in frame.groupby("series_id", sort=True)
    ]
    parts = [p for p in parts if not p.empty]
    out = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=COLUMNS)
    log.info(
        "anomalies",
        extra={
            "target": target.id,
            "flagged": len(out),
            "recent": int(out["is_recent"].sum()) if len(out) else 0,
        },
    )
    return out
