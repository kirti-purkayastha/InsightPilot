"""Forecasting tests. Series built here are synthetic and used only to test the mechanics."""

import numpy as np
import pandas as pd
import pytest

from insightpilot.core.config import ForecastTarget
from insightpilot.forecasting.backtest import (
    backtest_and_forecast,
    prepare_series,
    results_to_frames,
)
from insightpilot.forecasting.metrics import mae, mase, rmse, seasonal_naive_scale


def _seasonal_series(n: int = 96, noise: float = 0.5, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    t = np.arange(n)
    y = 100 + 0.5 * t + 10 * np.sin(2 * np.pi * t / 12) + rng.normal(0, noise, n)
    return pd.DataFrame({"ds": pd.date_range("2015-01-01", periods=n, freq="MS"), "y": y})


def test_metrics() -> None:
    y, yhat = np.array([1.0, 2.0, 3.0]), np.array([1.0, 3.0, 5.0])
    assert mae(y, yhat) == pytest.approx(1.0)
    assert rmse(y, yhat) == pytest.approx(np.sqrt(5 / 3))
    hist = np.array([1.0, 2.0, 1.0, 2.0, 1.0, 2.0])
    assert seasonal_naive_scale(hist, 2) == pytest.approx(0.0, nan_ok=True) or np.isnan(
        seasonal_naive_scale(hist, 2)
    )
    assert seasonal_naive_scale(np.array([1.0, 3.0, 6.0]), 12) == pytest.approx(
        2.5
    )  # lag-1 fallback
    assert np.isnan(seasonal_naive_scale(np.array([1.0]), 12))
    assert mase(y, yhat, 2.0) == pytest.approx(0.5)
    assert np.isnan(mase(y, yhat, float("nan")))


def test_prepare_series_validates_and_sorts() -> None:
    with pytest.raises(ValueError, match="ds and y"):
        prepare_series(pd.DataFrame({"x": [1]}))
    df = prepare_series(
        pd.DataFrame({"ds": ["2020-02-01", "2020-01-01", "2020-01-01"], "y": [2, 1, 3]})
    )
    assert df["y"].tolist() == [3.0, 2.0] and (df["unique_id"] == "series").all()


def test_models_beat_baseline_on_trending_seasonal_series() -> None:
    target = ForecastTarget(id="t", label="t", sql="", models=["AutoETS"], n_windows=3)
    res = backtest_and_forecast(target, _seasonal_series())
    m = res.metrics.set_index("model")
    assert set(m.index) == {"AutoETS", "SeasonalNaive"}
    assert m.loc["AutoETS", "mae"] < m.loc["SeasonalNaive", "mae"]
    assert res.selected_model == "AutoETS"
    assert len(res.forecast) == target.horizon
    assert (res.forecast["lo95"] <= res.forecast["yhat"]).all()
    assert (res.forecast["yhat"] <= res.forecast["hi95"]).all()
    assert len(res.backtest) == 2 * target.n_windows * target.horizon
    frames = results_to_frames([res])
    assert set(frames) == {
        "ml_backtest_metrics",
        "ml_backtest_predictions",
        "ml_forecasts",
        "ml_forecast_runs",
    }
    assert results_to_frames([]) == {}


def test_baseline_can_win_and_is_reported_honestly() -> None:
    # Pure seasonal pattern, no trend/noise: seasonal naive is perfect.
    t = np.arange(72)
    frame = pd.DataFrame(
        {
            "ds": pd.date_range("2018-01-01", periods=72, freq="MS"),
            "y": 50 + 10 * np.sin(2 * np.pi * t / 12),
        }
    )
    target = ForecastTarget(id="t", label="t", sql="", models=["Naive"], n_windows=2)
    res = backtest_and_forecast(target, frame)
    assert res.selected_model == "SeasonalNaive"
    assert res.run["baseline_won"] is True
    naive = res.metrics.set_index("model").loc["Naive"]
    assert naive["skill_vs_baseline_pct"] < 0


def test_too_short_series_raises() -> None:
    target = ForecastTarget(id="t", label="t", sql="")
    with pytest.raises(ValueError, match="need at least"):
        backtest_and_forecast(target, _seasonal_series(n=20))
