"""Forecast accuracy metrics."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]


def mae(y: FloatArray, yhat: FloatArray) -> float:
    """Mean absolute error."""
    return float(np.mean(np.abs(np.asarray(y) - np.asarray(yhat))))


def rmse(y: FloatArray, yhat: FloatArray) -> float:
    """Root mean squared error."""
    return float(np.sqrt(np.mean((np.asarray(y) - np.asarray(yhat)) ** 2)))


def seasonal_naive_scale(history: FloatArray, season_length: int) -> float:
    """In-sample MAE of the seasonal-naive forecast: the MASE denominator.

    Falls back to lag-1 differences when the history is shorter than two seasons.
    Returns ``nan`` if the scale is zero or cannot be computed.
    """
    h = np.asarray(history, dtype=float)
    m = season_length if len(h) > 2 * season_length else 1
    if len(h) <= m:
        return float("nan")
    scale = float(np.mean(np.abs(h[m:] - h[:-m])))
    return scale if scale > 0 else float("nan")


def mase(y: FloatArray, yhat: FloatArray, scale: float) -> float:
    """Mean absolute scaled error: MAE divided by the in-sample seasonal-naive MAE.

    Below 1 means the forecast beats the in-sample seasonal-naive benchmark.
    """
    return mae(y, yhat) / scale if scale and np.isfinite(scale) else float("nan")
