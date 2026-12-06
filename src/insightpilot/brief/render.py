"""Render the brief: matplotlib charts (static, print-friendly) -> Jinja2 HTML -> PDF."""

from __future__ import annotations

import base64
import io
import re
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from jinja2 import Environment, PackageLoader, select_autoescape
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from insightpilot.brief.facts import BriefFacts
from insightpilot.brief.narrative import summary
from insightpilot.core.config import ChartSpec
from insightpilot.llm.client import LLMClient
from insightpilot.ui.figures import GRID, MUTED, OTHER, SERIES, TEXT
from insightpilot.ui.service import DomainService

_env = Environment(
    loader=PackageLoader("insightpilot.brief", "templates"),
    autoescape=select_autoescape(["html", "j2"]),
)


def _num(value: float) -> str:
    """Table number: thousands separators for large values, 4 significant digits otherwise."""
    v = float(value)
    return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.4g}"


_env.filters["num"] = _num


def _png(fig: Figure) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _axes(title: str, size: tuple[float, float] = (7.2, 2.5)) -> tuple[Figure, Axes]:
    fig, ax = plt.subplots(figsize=size)
    ax.set_title(title, loc="left", fontsize=10, color=TEXT, fontweight="bold")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=8)
    ax.grid(axis="y", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    return fig, ax


def chart_png(spec: ChartSpec, frame: pd.DataFrame) -> str:
    """Static rendering of a config chart (same palette and rules as the app)."""
    fig, ax = _axes(spec.title)
    if frame.empty:
        ax.text(0.5, 0.5, "No data", ha="center", va="center", color=MUTED, transform=ax.transAxes)
        return _png(fig)
    if spec.kind == "barh":
        data = frame.sort_values(spec.x).tail(10)
        fig.set_size_inches(7.2, 0.26 * len(data) + 0.8)
        ax.barh(
            data[spec.y].astype(str).str.slice(0, 48), data[spec.x], color=SERIES[0], height=0.6
        )
        ax.grid(axis="y", visible=False)
        ax.grid(axis="x", color=GRID, linewidth=0.6)
        return _png(fig)
    groups = list(frame.groupby(spec.color, sort=False)) if spec.color else [(spec.y, frame)]
    for i, (name, data) in enumerate(groups[: len(SERIES)]):
        color = OTHER if str(name) == "Other" else SERIES[i]
        x = pd.to_datetime(data[spec.x]) if spec.kind != "bar" else data[spec.x]
        if spec.kind == "bar":
            ax.bar(x.astype(str), data[spec.y], color=color, label=str(name))
        else:
            ax.plot(x, data[spec.y], color=color, linewidth=1.6, label=str(name))
    if spec.kind != "bar":
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    if len(groups) > 1:
        ax.legend(frameon=False, fontsize=8, ncols=min(4, len(groups)), loc="upper left")
    return _png(fig)


def forecast_png(svc: DomainService, target_id: str, label: str) -> str:
    """History (last 6 years) with the forward forecast and 80% band."""
    b = svc.forecast_bundle(target_id)
    hist = b["history"].tail(72)
    fc = b["forecast"]
    fig, ax = _axes(label, (3.5, 2.2))
    ax.plot(hist["ds"], hist["y"], color=TEXT, linewidth=1.3, label="Actual")
    if not fc.empty:
        ds = pd.to_datetime(fc["ds"])
        ax.fill_between(
            ds,
            fc["lo80"],
            fc["hi80"],
            color=SERIES[0],
            alpha=0.25,
            linewidth=0,
            label="80% interval",
        )
        ax.plot(ds, fc["yhat"], color=SERIES[0], linewidth=1.6, linestyle=":", label="Forecast")
    ax.xaxis.set_major_locator(mdates.YearLocator(2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.legend(frameon=False, fontsize=7, loc="upper left")
    ax.title.set_fontsize(8.5)
    return _png(fig)


def _md_bold(text: str) -> str:
    """Escape, then turn **x** into <strong>x</strong> (the only markup bullets use)."""
    from markupsafe import escape

    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", str(escape(text)))


def render_html(svc: DomainService, facts: BriefFacts, llm: LLMClient | None = None) -> str:
    """The brief as a self-contained HTML document (images inlined)."""
    bullets, source = summary(facts, llm)
    template = _env.get_template("brief.html.j2")
    return template.render(
        f=facts,
        bullets=[_md_bold(b) for b in bullets],
        summary_source=source,
        charts=[chart_png(spec, frame) for spec, frame in facts.charts],
        forecast_charts=[forecast_png(svc, fc.target_id, fc.label) for fc in facts.forecasts],
        generated=date.today().strftime("%d %B %Y"),
    )


def html_to_pdf(html: str, out: Path | None = None) -> bytes:
    """Render HTML to PDF bytes (and write them to ``out`` if given)."""
    from weasyprint import HTML

    pdf = HTML(string=html).write_pdf()
    assert pdf is not None
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(pdf)
    return pdf


def build_brief(svc: DomainService, llm: LLMClient | None = None, out: Path | None = None) -> bytes:
    """Facts -> HTML -> PDF in one call."""
    from insightpilot.brief.facts import collect_facts

    return html_to_pdf(render_html(svc, collect_facts(svc), llm), out)
