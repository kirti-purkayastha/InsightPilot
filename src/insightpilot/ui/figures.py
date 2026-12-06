"""Plotly figures in one consistent, colour-blind-checked style.

Palette: the validated categorical order (blue, orange, aqua, yellow, magenta, green,
violet, red) assigned in fixed order by entity; past 8 series the caller folds to 'Other'.
One y-axis per chart, 2px lines, recessive grid, unified hover."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from insightpilot.core.config import ChartSpec

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
OTHER = "#9c9c9c"
TEXT = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"
CRITICAL = "#dc3c3d"
BAND_80 = "rgba(37,125,224,0.25)"
BAND_95 = "rgba(37,125,224,0.12)"


def rgba(hex_color: str, alpha: float) -> str:
    """``#rrggbb`` to an rgba() string."""
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alpha})"


def color_map(values: list[str]) -> dict[str, str]:
    """Fixed-order colours by entity; 'Other' is always gray."""
    out: dict[str, str] = {}
    i = 0
    for v in values:
        if v == "Other":
            out[v] = OTHER
        else:
            out[v] = SERIES[i % len(SERIES)]
            i += 1
    return out


def style(fig: go.Figure, title: str | None = None, height: int = 380) -> go.Figure:
    """Shared layout: white surface, recessive axes, legend on top, unified hover."""
    fig.update_layout(
        title={"text": title, "font": {"size": 15, "color": TEXT}, "x": 0} if title else None,
        height=height,
        margin={"l": 8, "r": 8, "t": 48 if title else 16, "b": 8},
        paper_bgcolor="white",
        plot_bgcolor="white",
        font={"family": "Inter, system-ui, sans-serif", "size": 12, "color": MUTED},
        legend={
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.0,
            "xanchor": "left",
            "x": 0,
            "title": None,
        },
        hovermode="x unified",
        hoverlabel={"bgcolor": "white", "font": {"color": TEXT}},
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, ticks="outside", tickcolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, linecolor=GRID)
    return fig


def _series_order(frame: pd.DataFrame, color: str, value: str) -> list[str]:
    totals = frame.groupby(color, observed=True)[value].sum().sort_values(ascending=False)
    order = [str(v) for v in totals.index if str(v) != "Other"]
    return order + (["Other"] if "Other" in set(frame[color].astype(str)) else [])


def chart_figure(spec: ChartSpec, frame: pd.DataFrame) -> go.Figure:
    """Figure for a config-defined chart."""
    fig = go.Figure()
    if frame.empty:
        fig.add_annotation(text="No data", showarrow=False, font={"size": 14, "color": MUTED})
        return style(fig, spec.title)
    if spec.kind == "barh":
        data = frame.sort_values(spec.x)
        fig.add_bar(
            x=data[spec.x],
            y=data[spec.y].astype(str),
            orientation="h",
            marker={"color": SERIES[0], "cornerradius": 4},
            hovertemplate="%{y}: %{x:,}<extra></extra>",
        )
        style(fig, spec.title, height=max(300, 28 * len(data) + 80))
        fig.update_layout(hovermode="closest")
        fig.update_xaxes(showgrid=True, gridcolor=GRID)
        fig.update_yaxes(showgrid=False)
        return fig
    groups: list[tuple[str, pd.DataFrame]]
    if spec.color:
        order = _series_order(frame, spec.color, spec.y)
        groups = [(name, frame[frame[spec.color].astype(str) == name]) for name in order]
    else:
        groups = [(spec.y, frame)]
    colors = color_map([g for g, _ in groups])
    for name, data in groups:
        c = colors[name]
        if spec.kind == "line":
            fig.add_scatter(
                x=data[spec.x],
                y=data[spec.y],
                name=name,
                mode="lines",
                line={"width": 2, "color": c},
            )
        elif spec.kind == "area":
            fig.add_scatter(
                x=data[spec.x],
                y=data[spec.y],
                name=name,
                mode="lines",
                fill="tozeroy",
                line={"width": 2, "color": c},
                fillcolor=rgba(c, 0.15),
            )
        else:
            fig.add_bar(
                x=data[spec.x],
                y=data[spec.y],
                name=name,
                marker={"color": c, "line": {"color": "white", "width": 1}},
            )
    if spec.kind == "bar" and spec.color:
        fig.update_layout(barmode="stack", bargap=0.25)
    style(fig, spec.title)
    fig.update_layout(showlegend=len(groups) > 1)
    return fig


def explore_figure(frame: pd.DataFrame, dimension: str, measure: str, title: str) -> go.Figure:
    """Stacked area-free line chart of a measure split by dimension (one axis)."""
    spec = ChartSpec(
        id="explore", title=title, sql="-", kind="line", x="period", y=measure, color=dimension
    )
    return chart_figure(spec, frame)


def forecast_figure(
    history: pd.DataFrame,
    forecast: pd.DataFrame,
    title: str,
    unit: str = "",
    show_last: int | None = 72,
) -> go.Figure:
    """Actuals plus forecast with 80%/95% prediction bands."""
    hist = history.tail(show_last) if show_last else history
    fig = go.Figure()
    if not forecast.empty:
        ds = pd.to_datetime(forecast["ds"])
        for lo, hi, fill, name in (
            ("lo95", "hi95", BAND_95, "95% interval"),
            ("lo80", "hi80", BAND_80, "80% interval"),
        ):
            fig.add_scatter(
                x=ds,
                y=forecast[hi],
                mode="lines",
                line={"width": 0},
                showlegend=False,
                hoverinfo="skip",
            )
            fig.add_scatter(
                x=ds,
                y=forecast[lo],
                mode="lines",
                line={"width": 0},
                fill="tonexty",
                fillcolor=fill,
                name=name,
                hoverinfo="skip",
            )
    fig.add_scatter(
        x=hist["ds"], y=hist["y"], name="Actual", mode="lines", line={"width": 2, "color": TEXT}
    )
    if not forecast.empty:
        model = str(forecast["model"].iloc[0])
        fig.add_scatter(
            x=pd.to_datetime(forecast["ds"]),
            y=forecast["yhat"],
            name=f"Forecast ({model})",
            mode="lines+markers",
            line={"width": 2, "color": SERIES[0], "dash": "dot"},
            marker={"size": 8},
        )
    style(fig, title)
    if unit:
        fig.update_yaxes(title={"text": unit, "font": {"size": 11}})
    return fig


def backtest_figure(history: pd.DataFrame, backtest: pd.DataFrame, title: str) -> go.Figure:
    """Actuals vs what each model predicted in the rolling-origin backtest."""
    fig = go.Figure()
    start = pd.to_datetime(backtest["ds"]).min() if not backtest.empty else None
    hist = (
        history[history["ds"] >= start - pd.DateOffset(months=12)] if start is not None else history
    )
    fig.add_scatter(
        x=hist["ds"],
        y=hist["y"],
        name="Actual",
        mode="lines+markers",
        line={"width": 2, "color": TEXT},
        marker={"size": 6},
    )
    models = list(dict.fromkeys(backtest["model"])) if not backtest.empty else []
    colors = color_map(models)
    for model in models:
        data = backtest[backtest["model"] == model]
        # average over windows that predicted the same date: one line per model
        agg = data.groupby("ds", as_index=False)["yhat"].mean()
        dash = "dash" if model == "SeasonalNaive" else "solid"
        fig.add_scatter(
            x=pd.to_datetime(agg["ds"]),
            y=agg["yhat"],
            name=model,
            mode="lines",
            line={"width": 2, "color": colors[model], "dash": dash},
        )
    return style(fig, title)


def anomaly_figure(series: pd.DataFrame, flags: pd.DataFrame, title: str) -> go.Figure:
    """A series with its flagged points marked (icon + label in hover, not colour alone)."""
    fig = go.Figure()
    fig.add_scatter(
        x=series["ds"],
        y=series["y"],
        name="Observed",
        mode="lines",
        line={"width": 2, "color": SERIES[0]},
    )
    if not flags.empty:
        fig.add_scatter(
            x=flags["ds"],
            y=flags["y"],
            name="⚠ Anomaly",
            mode="markers",
            marker={
                "size": 11,
                "color": CRITICAL,
                "symbol": "diamond",
                "line": {"color": "white", "width": 2},
            },
            text=flags["explanation"],
            hovertemplate="%{text}<extra>⚠ anomaly</extra>",
        )
    return style(fig, title)


def spc_figure(points: pd.DataFrame, title: str, unit: str = "") -> go.Figure:
    """XmR chart: the series, centre line, 3-sigma limits, and special-cause signals marked
    with an icon and an explanation (never colour alone). The baseline window is shaded."""
    fig = go.Figure()
    tested = points[points["tested"]]
    history = points[~points["tested"]]
    if not history.empty:
        fig.add_scatter(
            x=history["ds"],
            y=history["y"],
            name="Before baseline (not tested)",
            mode="lines",
            line={"width": 2, "color": OTHER},
        )
    fig.add_scatter(
        x=tested["ds"],
        y=tested["y"],
        name=unit or "Observed",
        mode="lines+markers",
        line={"width": 2, "color": SERIES[0]},
        marker={"size": 6},
    )
    x = [tested["ds"].min(), tested["ds"].max()]
    for col, name, dash in (("ucl", "Upper limit", "dash"), ("centre", "Centre", "solid")):
        fig.add_scatter(
            x=x,
            y=[tested[col].iloc[0]] * 2,
            name=name,
            mode="lines",
            line={"width": 1.5, "color": MUTED, "dash": dash},
            hoverinfo="skip",
        )
    fig.add_scatter(
        x=x,
        y=[tested["lcl"].iloc[0]] * 2,
        name="Lower limit",
        mode="lines",
        line={"width": 1.5, "color": MUTED, "dash": "dash"},
        hoverinfo="skip",
        showlegend=False,
    )
    base = points[points["in_baseline"]]
    if not base.empty:
        fig.add_vrect(
            x0=base["ds"].min(),
            x1=base["ds"].max(),
            fillcolor=GRID,
            opacity=0.5,
            line_width=0,
            layer="below",
            annotation_text="Baseline",
            annotation_position="top left",
            annotation_font={"size": 11, "color": MUTED},
        )
    sig = points[points["signal"]]
    if not sig.empty:
        fig.add_scatter(
            x=sig["ds"],
            y=sig["y"],
            name="⚠ Special cause",
            mode="markers",
            marker={
                "size": 11,
                "color": CRITICAL,
                "symbol": "diamond",
                "line": {"color": "white", "width": 2},
            },
            text=sig["explanation"],
            hovertemplate="%{text}<extra>⚠ signal</extra>",
        )
    return style(fig, title)


def rate_figure(estimates: pd.DataFrame, title: str, unit: str, reference_group: str) -> go.Figure:
    """Rates by group for one period with confidence intervals (a forest plot); the
    reference (total) rate is a vertical line, not another dot."""
    ref = estimates[estimates["group_name"] == reference_group]
    groups = estimates[estimates["group_name"] != reference_group].sort_values("rate")
    fig = go.Figure()
    fig.add_scatter(
        x=groups["rate"],
        y=groups["group_name"],
        mode="markers",
        name=unit,
        marker={"size": 10, "color": SERIES[0]},
        error_x={
            "type": "data",
            "symmetric": False,
            "array": groups["rate_hi"] - groups["rate"],
            "arrayminus": groups["rate"] - groups["rate_lo"],
            "color": SERIES[0],
            "thickness": 2,
            "width": 6,
        },
        customdata=groups[["rate_lo", "rate_hi", "events", "population"]],
        hovertemplate="%{y}: %{x:,.1f} (CI %{customdata[0]:,.1f}–%{customdata[1]:,.1f})<br>"
        "%{customdata[2]:,} events / %{customdata[3]:,.0f} people<extra></extra>",
    )
    if not ref.empty:
        value = float(ref["rate"].iloc[0])
        fig.add_vline(
            x=value,
            line={"color": TEXT, "dash": "dash", "width": 1.5},
            annotation_text=f"{reference_group}: {value:,.1f}",
            annotation_position="top",
            annotation_font={"size": 11, "color": TEXT},
        )
    fig = style(fig, title, height=max(260, 60 * len(groups) + 120))
    fig.update_layout(hovermode="closest", showlegend=False)
    fig.update_xaxes(title={"text": unit, "font": {"size": 12}})
    return fig


def rate_trend_figure(estimates: pd.DataFrame, title: str, unit: str) -> go.Figure:
    """Each group's rate over periods, with its confidence interval as error bars."""
    fig = go.Figure()
    names = list(dict.fromkeys(estimates["group_name"]))
    colors = color_map(names)
    for name in names:
        data = estimates[estimates["group_name"] == name]
        fig.add_scatter(
            x=data["period"],
            y=data["rate"],
            name=name,
            mode="lines+markers",
            line={"width": 2, "color": colors[name]},
            marker={"size": 6},
            error_y={
                "type": "data",
                "symmetric": False,
                "array": data["rate_hi"] - data["rate"],
                "arrayminus": data["rate"] - data["rate_lo"],
                "color": colors[name],
                "thickness": 1,
                "width": 3,
            },
        )
    fig = style(fig, title)
    fig.update_yaxes(title={"text": unit, "font": {"size": 12}})
    return fig
