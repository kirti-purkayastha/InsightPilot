"""Presentation logic shared by the app and the brief: formats, data service, figures."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from insightpilot.core.config import ChartSpec
from insightpilot.core.registry import get_domain, list_domains
from insightpilot.ui.figures import (
    anomaly_figure,
    backtest_figure,
    chart_figure,
    color_map,
    explore_figure,
    forecast_figure,
    rgba,
)
from insightpilot.ui.format import delta_color, format_delta, format_value
from insightpilot.ui.service import DomainService


@pytest.mark.parametrize(
    ("value", "fmt", "expected"),
    [
        (12321, "int", "12,321"),
        (78.61, "pct", "78.6%"),
        (2.5, "rate", "2.50%"),
        (1.42133, "fx", "1.4213"),
        (39.4, "bp", "39 bp"),
        (0.5, "pp", "0.5 pp"),
        (3.14159, "float", "3.14"),
        ("infliximab", "text", "infliximab"),
        (None, "int", "—"),
        (float("nan"), "pct", "—"),
    ],
)
def test_format_value(value: object, fmt: str, expected: str) -> None:
    assert format_value(value, fmt) == expected


def test_format_delta_and_color() -> None:
    assert format_delta(71.7, "pct") == "+71.7%"
    assert format_delta(-2.5, "pct") == "-2.5%"
    assert format_delta(0, "pp") == "±0.00 pp"
    assert format_delta(25, "bp") == "+25 bp"
    assert format_delta(-3, "int") == "-3"
    assert format_delta(1.5, "float") == "+1.50"
    assert format_delta(None, "pct") is None and format_delta(1, None) is None
    assert delta_color(None) == "off" and delta_color(True) == "normal"
    assert delta_color(False) == "inverse"


def test_colors() -> None:
    cmap = color_map(["a", "Other", "b"])
    assert cmap["Other"] == "#9c9c9c" and cmap["a"] != cmap["b"]
    assert rgba("#257de0", 0.5) == "rgba(37,125,224,0.5)"


@pytest.fixture(scope="module", params=["drug_shortages", "canada_macro"])
def svc(request: pytest.FixtureRequest, trained_root: Path) -> DomainService:
    return DomainService(get_domain(request.param, trained_root))


def test_service_kpis_charts_meta(svc: DomainService) -> None:
    kpis = svc.kpis()
    assert kpis and all(k.value for k in kpis)
    assert len(svc.kpis([svc.config.kpis[0].id])) == 1
    assert "data_as_of" in svc.meta()
    for spec, frame in svc.charts("overview"):
        assert chart_figure(spec, frame).data is not None


def test_service_explore(svc: DomainService) -> None:
    ex = svc.config.explore
    assert ex is not None
    lo, hi = svc.date_bounds()
    dim = ex.default_dimension
    frame = svc.explore(ex.default_measure, dim, lo, hi, "year", top_n=2)
    assert frame[dim].nunique() <= 3 and isinstance(frame["period"].iloc[0], date)
    values = svc.dimension_values(dim)
    filtered = svc.explore(ex.default_measure, dim, lo, hi, filters={dim: values[:1]})
    assert set(filtered[dim]) == {values[0]}
    explore_figure(frame, dim, ex.default_measure, "t")
    with pytest.raises(ValueError):
        svc.explore("drop table x", dim, lo, hi)
    with pytest.raises(ValueError):
        svc.explore(ex.default_measure, dim, lo, hi, grain="century")
    with pytest.raises(ValueError):
        svc.explore(ex.default_measure, dim, lo, hi, filters={"evil": ["x"]})


def test_service_forecasts_and_anomalies(svc: DomainService) -> None:
    runs = svc.forecast_runs()
    assert list(runs["target_id"]) == [t.id for t in svc.config.forecasting]
    bundle = svc.forecast_bundle(runs["target_id"].iloc[0])
    assert {"history", "forecast", "backtest", "metrics"} <= set(bundle)
    assert bundle["metrics"]["is_selected"].sum() == 1
    forecast_figure(bundle["history"], bundle["forecast"], "t", "unit")
    backtest_figure(bundle["history"], bundle["backtest"], "t")
    flags = svc.anomalies()
    if not flags.empty:
        target = str(flags["target_id"].iloc[0])
        assert set(svc.anomalies(target)["target_id"]) == {target}
        anomaly_figure(flags.head(5), flags.head(2), "t")
    assert svc.anomalies(recent_only=True)["is_recent"].all()


def test_kpi_failures_are_contained(svc: DomainService) -> None:
    broken = svc.config.kpis[0].model_copy(update={"sql": "select * from nope"})
    assert svc.kpi(broken).value == "n/a"  # type: ignore[union-attr]
    assert svc.kpi(broken.model_copy(update={"optional": True})) is None
    empty = broken.model_copy(update={"sql": "select null as value"})
    assert svc.kpi(empty).value == "—"  # type: ignore[union-attr]


def test_figures_handle_empty_and_kinds() -> None:
    frame = pd.DataFrame({"x": [1, 2], "y": [3, 4], "c": ["a", "Other"]})
    for kind in ("line", "bar", "barh", "area"):
        spec = ChartSpec(
            id="t",
            title="t",
            sql="-",
            kind=kind,
            x="x",
            y="y",
            color="c" if kind != "barh" else None,
        )
        assert chart_figure(spec, frame).data
    empty = ChartSpec(id="t", title="t", sql="-", x="x", y="y")
    assert not chart_figure(empty, frame.head(0)).data
    empty_fc = pd.DataFrame(columns=["ds", "yhat", "lo80", "hi80", "lo95", "hi95", "model"])
    hist = pd.DataFrame({"ds": pd.to_datetime(["2024-01-01"]), "y": [1.0]})
    assert len(forecast_figure(hist, empty_fc, "t").data) == 1
    assert len(backtest_figure(hist, pd.DataFrame(columns=["ds", "model", "yhat"]), "t").data) == 1


@pytest.mark.parametrize("name", list_domains())
def test_explore_config_is_consistent(name: str) -> None:
    ex = get_domain(name).config.explore
    assert ex is None or (
        ex.default_measure in ex.measures and ex.default_dimension in ex.dimensions
    )
