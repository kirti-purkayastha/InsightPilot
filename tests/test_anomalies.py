"""Anomaly tests on synthetic series with an injected spike (mechanics only)."""

import numpy as np
import pandas as pd
import pytest

from insightpilot.anomalies.detect import detect, robust_z
from insightpilot.core.config import AnomalyTarget


def _frame(n: int = 60, spike_at: int = 55) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    t = np.arange(n)
    y = 200 + 20 * np.sin(2 * np.pi * t / 12) + rng.normal(0, 2, n)
    y[spike_at] += 80
    return pd.DataFrame(
        {"series_id": "A", "ds": pd.date_range("2019-01-01", periods=n, freq="MS"), "y": y}
    )


def test_robust_z_ignores_outlier_in_scale() -> None:
    z = robust_z(np.array([1.0, 1.1, 0.9, 1.0, 50.0]))
    assert z[-1] > 50
    assert np.allclose(robust_z(np.array([2.0, 2.0, 2.0])), 0.0)


def test_stl_flags_injected_spike_with_explanation() -> None:
    target = AnomalyTarget(id="a", label="a", sql="", threshold=4, lookback=12, unit="reports")
    out = detect(target, _frame())
    assert 1 <= len(out) <= 3
    row = out.sort_values("score", ascending=False).iloc[0]
    assert str(row["ds"]) == "2023-08-01" and row["direction"] == "spike" and row["is_recent"]
    assert "Aug 2023" in row["explanation"] and "expected" in row["explanation"]


def test_robust_z_method_on_returns() -> None:
    rng = np.random.default_rng(2)
    y = rng.normal(0, 0.003, 400)
    y[390] = -0.05
    frame = pd.DataFrame(
        {"series_id": "FX", "ds": pd.date_range("2024-01-01", periods=400, freq="D"), "y": y}
    )
    target = AnomalyTarget(
        id="fx",
        label="fx",
        sql="",
        method="robust_z",
        threshold=6,
        min_points=250,
        lookback=30,
        unit="log return",
    )
    out = detect(target, frame)
    assert out["ds"].astype(str).tolist() == ["2025-01-25"]
    assert out.iloc[0]["direction"] == "drop" and "-5.00%" in out.iloc[0]["explanation"]


def test_short_series_and_bad_columns() -> None:
    target = AnomalyTarget(id="a", label="a", sql="", min_points=100)
    assert detect(target, _frame()).empty
    with pytest.raises(ValueError, match="series_id"):
        detect(target, pd.DataFrame({"ds": [], "y": []}))


def test_noise_scale_is_not_fooled_by_overfit_residuals() -> None:
    from insightpilot.anomalies.detect import stl_noise_scale

    # perfectly periodic series with a perfect fit: no spread -> floor of 1% of the level
    y = np.tile([1.0, 2.0, 3.0, 4.0], 6)
    assert stl_noise_scale(y, np.zeros(24), 4) == pytest.approx(0.025)
    assert stl_noise_scale(np.zeros(24), np.zeros(24), 4) == 1.0
    noisy = np.random.default_rng(0).normal(0, 2, 240)
    assert 1.0 < stl_noise_scale(noisy, noisy * 0.01, 12) < 3.0


def test_new_series_with_leading_zeros_is_not_flagged_everywhere() -> None:
    rng = np.random.default_rng(3)
    y = np.concatenate([np.zeros(40), 100 + rng.normal(0, 5, 40)])
    frame = pd.DataFrame(
        {"series_id": "new", "ds": pd.date_range("2015-01-01", periods=80, freq="MS"), "y": y}
    )
    out = detect(AnomalyTarget(id="a", label="a", sql="", threshold=3.5), frame)
    assert len(out) <= 2
    assert (out["score"].abs() < 100).all()


def test_quarterly_series_labelled_as_quarters() -> None:
    rng = np.random.default_rng(2)
    n = 40
    t = np.arange(n)
    y = 1000 + 80 * np.sin(2 * np.pi * t / 4) + rng.normal(0, 5, n)
    y[30] -= 500
    frame = pd.DataFrame(
        {"series_id": "Q", "ds": pd.date_range("2015-01-01", periods=n, freq="QS"), "y": y}
    )
    target = AnomalyTarget(id="q", label="q", sql="", period=4, min_points=24, lookback=12)
    out = detect(target, frame)
    assert "Jul–Sep 2022" in out.sort_values("score").iloc[0]["explanation"]
