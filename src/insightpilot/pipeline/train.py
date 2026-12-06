"""Backtest + forecast every configured target, run anomaly detection, and compute the
statistics tables (SPC charts, population rates and rate-ratio tests)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd

from insightpilot.anomalies.detect import COLUMNS as ANOMALY_COLUMNS
from insightpilot.anomalies.detect import detect
from insightpilot.core.db import connect_warehouse
from insightpilot.core.logging import get_logger
from insightpilot.core.registry import Domain
from insightpilot.forecasting.backtest import (
    ForecastResult,
    backtest_and_forecast,
    results_to_frames,
)
from insightpilot.stats import rates, spc

log = get_logger(__name__)


@dataclass
class TrainSummary:
    """What the train step produced."""

    forecasts: list[ForecastResult] = field(default_factory=list)
    anomalies: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=ANOMALY_COLUMNS))
    stats: dict[str, pd.DataFrame] = field(default_factory=dict)


def _concat(parts: list[pd.DataFrame], columns: list[str]) -> pd.DataFrame:
    parts = [p for p in parts if not p.empty]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=columns)


def compute_stats(domain: Domain, query: Callable[[str], pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """SPC charts and population rates for every configured target (empty tables if none)."""
    cfg = domain.config
    return {
        "stat_spc": _concat([spc.run_spc(t, query(t.sql)) for t in cfg.spc], spc.COLUMNS),
        "stat_rates": _concat(
            [rates.rate_estimates(t, query(t.sql)) for t in cfg.rates], rates.ESTIMATE_COLUMNS
        ),
        "stat_rate_tests": _concat(
            [rates.rate_tests(t, query(t.sql)) for t in cfg.rates], rates.TEST_COLUMNS
        ),
    }


def run_train(domain: Domain) -> TrainSummary:
    """Run all forecast and anomaly targets and write ``ml.*`` tables to the warehouse."""
    summary = TrainSummary()
    con = connect_warehouse(domain.paths, read_only=False)
    try:
        for target in domain.config.forecasting:
            frame = con.execute(target.sql).df()
            summary.forecasts.append(backtest_and_forecast(target, frame))
        parts = [detect(t, con.execute(t.sql).df()) for t in domain.config.anomalies]
        parts = [p for p in parts if not p.empty]
        if parts:
            summary.anomalies = pd.concat(parts, ignore_index=True)
        summary.stats = compute_stats(domain, lambda sql: con.execute(sql).df())
        tables = results_to_frames(summary.forecasts)
        tables["ml_anomalies"] = summary.anomalies
        tables.update(summary.stats)
        for name, frame in tables.items():
            con.register("_frame", frame)
            con.execute(f"create or replace table ml.{name} as select * from _frame")
            con.unregister("_frame")
            log.info("wrote table", extra={"table": f"ml.{name}", "rows": len(frame)})
    finally:
        con.close()
    return summary
