"""Forecasts (with honest backtests against a naive baseline) and anomalies."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from common import current_domain, friendly_errors, page_header, service
from insightpilot.core.registry import get_domain
from insightpilot.ui.figures import anomaly_figure, backtest_figure, forecast_figure

domain = current_domain()
cfg = get_domain(domain).config
page_header(
    "Forecasts & anomalies",
    "Every model is backtested on rolling origins against a seasonal-naive baseline. The "
    "forecast uses whichever had the lowest error, even if that is the baseline.",
)

tab_f, tab_a = st.tabs(["Forecasts", "Anomalies"])

with tab_f, friendly_errors("forecasts"):
    svc = service(domain)
    runs = svc.forecast_runs()
    labels = dict(zip(runs["target_id"], runs["label"], strict=True))
    target_id = st.selectbox("Series", list(labels), format_func=lambda t: labels[t])
    run = runs.set_index("target_id").loc[target_id]
    b = svc.forecast_bundle(target_id)
    metrics = b["metrics"]
    sel = metrics[metrics["is_selected"]].iloc[0]
    base = metrics[metrics["is_baseline"]].iloc[0]
    c1, c2, c3 = st.columns(3)
    c1.metric("Selected model", str(sel["model"]), border=True)
    c2.metric(
        "Backtest MAE",
        f"{sel['mae']:,.4g}",
        border=True,
        delta=f"{sel['skill_vs_baseline_pct']:+.0f}% vs baseline"
        if not sel["is_baseline"]
        else None,
    )
    c3.metric("Baseline (seasonal naive) MAE", f"{base['mae']:,.4g}", border=True)
    if bool(run["baseline_won"]):
        st.warning(
            "The naive baseline beat every model here, so the forecast is the baseline. "
            "That is a finding, not a failure.",
            icon="ℹ️",
        )
    st.plotly_chart(
        forecast_figure(b["history"], b["forecast"], str(run["label"]), str(run["unit"])),
        use_container_width=True,
    )
    with st.expander("Forecast table"):
        st.dataframe(
            b["forecast"].drop(columns=["target_id"]), hide_index=True, use_container_width=True
        )
    st.subheader("How good is it? Rolling-origin backtest")
    st.plotly_chart(
        backtest_figure(b["history"], b["backtest"], "Backtest predictions vs actual"),
        use_container_width=True,
    )
    st.dataframe(
        metrics.rename(columns={"skill_vs_baseline_pct": "skill vs baseline (%)"}),
        hide_index=True,
        use_container_width=True,
        column_config={
            "mae": st.column_config.NumberColumn(format="%.4g"),
            "rmse": st.column_config.NumberColumn(format="%.4g"),
            "mase": st.column_config.NumberColumn(format="%.3f"),
        },
    )
    st.caption(
        "MASE < 1 means better than the in-sample seasonal-naive forecast. "
        "See docs/model_card.md for the method and limitations."
    )

with tab_a, friendly_errors("anomalies"):
    svc = service(domain)
    targets = {t.id: t for t in cfg.anomalies}
    c1, c2 = st.columns([2, 1])
    target_id = c1.selectbox("Scan", list(targets), format_func=lambda t: targets[t].label)
    recent = c2.toggle("Recent only", value=False)
    flags = svc.anomalies(target_id, recent_only=recent)
    st.caption(
        f"{len(flags)} flagged points · threshold {targets[target_id].threshold} "
        f"({targets[target_id].method})"
    )
    if flags.empty:
        st.success("Nothing unusual flagged.", icon="✅")
    else:
        series_ids = list(dict.fromkeys(flags["series_id"]))
        sid = st.selectbox("Series", series_ids)
        all_points = svc.query(targets[target_id].sql)
        series = all_points[all_points["series_id"].astype(str) == sid].copy()
        series["ds"] = pd.to_datetime(series["ds"])
        f = flags[flags["series_id"] == sid].copy()
        f["ds"] = pd.to_datetime(f["ds"])
        st.plotly_chart(
            anomaly_figure(series, f, f"{targets[target_id].label}: {sid}"),
            use_container_width=True,
        )
        st.dataframe(
            flags[
                [
                    "series_id",
                    "ds",
                    "y",
                    "expected",
                    "score",
                    "direction",
                    "is_recent",
                    "explanation",
                ]
            ],
            hide_index=True,
            use_container_width=True,
        )
