"""Rolling-origin backtest, model selection and final forecast for one target series."""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from datetime import UTC, datetime

import numpy as np
import pandas as pd

from insightpilot.core.config import ForecastTarget
from insightpilot.core.logging import get_logger
from insightpilot.forecasting.metrics import mae, mase, rmse, seasonal_naive_scale

log = get_logger(__name__)
BASELINE = "SeasonalNaive"
# Tie-break order when backtest MAEs are equal (to 6 significant digits): prefer simpler models.
SIMPLICITY = {"Naive": 0, "SeasonalNaive": 1, "AutoETS": 2, "AutoTheta": 3, "AutoARIMA": 4}
LEVELS = (80, 95)


@dataclass
class ForecastResult:
    """Everything produced for one target: metrics, backtest predictions and the forecast."""

    target_id: str
    selected_model: str
    metrics: pd.DataFrame
    backtest: pd.DataFrame
    forecast: pd.DataFrame
    run: dict[str, object] = field(default_factory=dict)


def _models(target: ForecastTarget) -> list[object]:
    from statsforecast.models import AutoARIMA, AutoETS, AutoTheta, Naive, SeasonalNaive

    factories = {
        "AutoETS": lambda: AutoETS(season_length=target.season_length),
        "AutoARIMA": lambda: AutoARIMA(season_length=target.season_length),
        "AutoTheta": lambda: AutoTheta(season_length=target.season_length),
        "Naive": Naive,
    }
    return [factories[name]() for name in target.models] + [
        SeasonalNaive(season_length=target.season_length)
    ]


def prepare_series(frame: pd.DataFrame) -> pd.DataFrame:
    """Validate a ``ds``/``y`` frame and convert it to statsforecast's long format."""
    missing = {"ds", "y"} - set(frame.columns)
    if missing:
        raise ValueError(f"Forecast SQL must return columns ds and y (missing {sorted(missing)})")
    df = frame[["ds", "y"]].dropna().copy()
    df["ds"] = pd.to_datetime(df["ds"])
    df["y"] = df["y"].astype(float)
    df = df.sort_values("ds").drop_duplicates("ds", keep="last")
    df.insert(0, "unique_id", "series")
    return df.reset_index(drop=True)


def backtest_and_forecast(target: ForecastTarget, frame: pd.DataFrame) -> ForecastResult:
    """Backtest every configured model plus the seasonal-naive baseline, select the model
    with the lowest backtest MAE (the baseline can win), and forecast ``horizon`` steps."""
    from statsforecast import StatsForecast

    df = prepare_series(frame)
    min_len = target.horizon + target.n_windows * target.step_size + 2 * target.season_length
    if len(df) < min_len:
        raise ValueError(f"{target.id}: {len(df)} points, need at least {min_len} to backtest")

    sf = StatsForecast(models=_models(target), freq=target.freq, n_jobs=1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cv = sf.cross_validation(
            df=df, h=target.horizon, n_windows=target.n_windows, step_size=target.step_size
        )
    model_names = [c for c in cv.columns if c not in {"unique_id", "ds", "cutoff", "y"}]
    first_cutoff = cv["cutoff"].min()
    scale = seasonal_naive_scale(
        df.loc[df["ds"] <= first_cutoff, "y"].to_numpy(), target.season_length
    )

    rows = []
    for name in model_names:
        rows.append(
            {
                "target_id": target.id,
                "model": name,
                "is_baseline": name == BASELINE,
                "mae": mae(cv["y"].to_numpy(), cv[name].to_numpy()),
                "rmse": rmse(cv["y"].to_numpy(), cv[name].to_numpy()),
                "mase": mase(cv["y"].to_numpy(), cv[name].to_numpy(), scale),
                "n_windows": target.n_windows,
                "horizon": target.horizon,
                "n_predictions": len(cv),
            }
        )
    metrics = pd.DataFrame(rows)
    baseline_mae = float(metrics.loc[metrics["is_baseline"], "mae"].iloc[0])
    metrics["skill_vs_baseline_pct"] = 100 * (1 - metrics["mae"] / baseline_mae)
    ranking = metrics.assign(
        _mae=metrics["mae"].map(lambda v: float(f"{v:.6g}")),
        _simplicity=metrics["model"].map(SIMPLICITY),
    ).sort_values(["_mae", "_simplicity"])
    selected = str(ranking.iloc[0]["model"])
    metrics["is_selected"] = metrics["model"] == selected
    metrics = metrics.round({"mae": 4, "rmse": 4, "mase": 4, "skill_vs_baseline_pct": 2})

    backtest = cv.melt(
        id_vars=["ds", "cutoff", "y"], value_vars=model_names, var_name="model", value_name="yhat"
    ).assign(target_id=target.id)[["target_id", "model", "cutoff", "ds", "y", "yhat"]]

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fc = sf.forecast(df=df, h=target.horizon, level=list(LEVELS))
    forecast = pd.DataFrame(
        {
            "target_id": target.id,
            "model": selected,
            "ds": fc["ds"],
            "yhat": fc[selected],
            **{f"lo{lv}": fc[f"{selected}-lo-{lv}"] for lv in LEVELS},
            **{f"hi{lv}": fc[f"{selected}-hi-{lv}"] for lv in LEVELS},
        }
    )
    run = {
        "target_id": target.id,
        "label": target.label,
        "unit": target.unit,
        "freq": target.freq,
        "selected_model": selected,
        "baseline_won": selected == BASELINE,
        "n_obs": len(df),
        "first_ds": df["ds"].min(),
        "last_ds": df["ds"].max(),
        "mase_scale": scale,
        "trained_at": datetime.now(UTC).replace(tzinfo=None),
    }
    log.info(
        "forecast target done",
        extra={"target": target.id, "selected": selected, "baseline_mae": round(baseline_mae, 3)},
    )
    return ForecastResult(target.id, selected, metrics, backtest, forecast, run)


def results_to_frames(results: list[ForecastResult]) -> dict[str, pd.DataFrame]:
    """Concatenate per-target results into the ``ml_*`` output tables."""
    if not results:
        return {}
    return {
        "ml_backtest_metrics": pd.concat([r.metrics for r in results], ignore_index=True),
        "ml_backtest_predictions": pd.concat([r.backtest for r in results], ignore_index=True),
        "ml_forecasts": pd.concat([r.forecast for r in results], ignore_index=True),
        "ml_forecast_runs": pd.DataFrame([r.run for r in results]).replace({np.nan: None}),
    }
