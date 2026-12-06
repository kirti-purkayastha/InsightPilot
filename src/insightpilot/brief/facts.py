"""Collect the facts a brief states. Every number in the brief comes from here."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from insightpilot.ui.format import format_value
from insightpilot.ui.service import DomainService, KpiValue


@dataclass
class ForecastFact:
    """Next-period forecast and how the model did in the backtest."""

    target_id: str
    label: str
    unit: str
    model: str
    baseline_won: bool
    next_ds: str
    next_value: str
    lo80: str
    hi80: str
    horizon_end: str
    horizon_value: str
    last_actual: str
    last_ds: str
    mae: float
    baseline_mae: float
    skill_pct: float


@dataclass
class BriefFacts:
    """Everything the brief can say, already formatted."""

    domain: str
    title: str
    subtitle: str
    data_as_of: str
    built_at: str
    kpis: list[KpiValue]
    forecasts: list[ForecastFact]
    anomalies: pd.DataFrame
    charts: list[tuple[Any, pd.DataFrame]] = field(default_factory=list)
    disclaimer: str = ""
    attribution: str = ""

    def as_prompt_text(self) -> str:
        """Compact fact sheet for the narrative prompt."""
        lines = [f"Data as of {self.data_as_of}.", "KPIs:"]
        for k in self.kpis:
            delta = f" ({k.delta} {k.spec.delta_label})" if k.delta else ""
            lines.append(f"- {k.spec.label}: {k.value}{delta}")
        lines.append("Forecasts (selected by rolling-origin backtest):")
        for f in self.forecasts:
            lines.append(
                f"- {f.label}: last actual {f.last_actual} ({f.last_ds}); next {f.next_ds} "
                f"forecast {f.next_value} (80% interval {f.lo80} to {f.hi80}) by {f.model}; "
                f"backtest MAE {f.mae:.4g} vs naive baseline {f.baseline_mae:.4g}"
            )
        lines.append("Recent anomalies:")
        if self.anomalies.empty:
            lines.append("- none flagged")
        for _, a in self.anomalies.iterrows():
            lines.append(f"- {a['explanation']}")
        return "\n".join(lines)


def _fmt_unit(x: float, unit: str) -> str:
    if "percent" in unit.lower() or unit.strip() == "%":
        return format_value(x, "rate")
    if "per us dollar" in unit.lower() or "per euro" in unit.lower():
        return format_value(x, "fx")
    return format_value(x, "int") if abs(x) >= 100 else format_value(x, "float")


def collect_facts(svc: DomainService) -> BriefFacts:
    """Compute KPIs, forecast summaries, recent anomalies and chart data for the brief."""
    cfg = svc.config
    spec = cfg.brief
    meta = svc.meta()
    kpis = svc.kpis(spec.kpis if spec else None)
    forecasts = []
    runs = svc.forecast_runs().set_index("target_id")
    for tid in spec.forecast_targets if spec else list(runs.index):
        if tid not in runs.index:
            continue
        run = runs.loc[tid]
        b = svc.forecast_bundle(tid)
        fc, hist, metrics = b["forecast"], b["history"], b["metrics"]
        if fc.empty or hist.empty:
            continue
        sel = metrics[metrics["is_selected"]].iloc[0]
        base = metrics[metrics["is_baseline"]].iloc[0]
        unit = str(run["unit"])
        first, last = fc.iloc[0], fc.iloc[-1]
        forecasts.append(
            ForecastFact(
                target_id=tid,
                label=str(run["label"]),
                unit=unit,
                model=str(sel["model"]),
                baseline_won=bool(run["baseline_won"]),
                next_ds=f"{pd.Timestamp(first['ds']):%b %Y}",
                next_value=_fmt_unit(float(first["yhat"]), unit),
                lo80=_fmt_unit(float(first["lo80"]), unit),
                hi80=_fmt_unit(float(first["hi80"]), unit),
                horizon_end=f"{pd.Timestamp(last['ds']):%b %Y}",
                horizon_value=_fmt_unit(float(last["yhat"]), unit),
                last_actual=_fmt_unit(float(hist["y"].iloc[-1]), unit),
                last_ds=f"{pd.Timestamp(hist['ds'].iloc[-1]):%b %Y}",
                mae=float(sel["mae"]),
                baseline_mae=float(base["mae"]),
                skill_pct=float(sel["skill_vs_baseline_pct"] or 0.0),
            )
        )
    frames = [svc.anomalies(t, recent_only=True) for t in (spec.anomaly_targets if spec else [])]
    frames = [f for f in frames if not f.empty]
    anomalies = (
        pd.concat(frames, ignore_index=True) if frames else svc.anomalies(recent_only=True).head(0)
    )
    if not anomalies.empty:
        # one row per series (its strongest flag), newest first: a brief is not a log
        anomalies = anomalies.sort_values("score", key=abs, ascending=False)
        anomalies = anomalies.drop_duplicates(["target_id", "series_id"])
        anomalies = anomalies.head(spec.max_anomalies if spec else 8)
        anomalies = anomalies.sort_values("ds", ascending=False).reset_index(drop=True)
    chart_ids = spec.charts if spec else []
    charts = [(cfg.chart(c), svc.chart_frame(cfg.chart(c))) for c in chart_ids]
    as_of = meta.get("data_as_of")
    return BriefFacts(
        domain=cfg.name,
        title=spec.title if spec else cfg.title,
        subtitle=cfg.tagline,
        data_as_of=f"{pd.Timestamp(as_of):%d %B %Y}" if as_of is not None else "unknown",
        built_at=f"{pd.Timestamp(meta['built_at']):%d %B %Y}",
        kpis=kpis,
        forecasts=forecasts,
        anomalies=anomalies,
        charts=charts,
        disclaimer=" ".join(cfg.disclaimer.split()),
        attribution=" ".join(cfg.attribution.split()),
    )
