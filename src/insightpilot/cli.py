"""Command-line entry point: ``insightpilot <command> <domain>``."""

from __future__ import annotations

import typer

from insightpilot import __version__
from insightpilot.core.registry import get_domain, list_domains

app = typer.Typer(help="InsightPilot pipeline and tooling.", no_args_is_help=True)
SAMPLE = typer.Option(False, "--sample", help="Use the small real-data sample shipped in the pack.")


@app.callback()
def main() -> None:
    """InsightPilot: ingest, transform, train, evaluate and report on a domain pack."""


@app.command()
def version() -> None:
    """Print the installed version."""
    typer.echo(__version__)


@app.command()
def domains() -> None:
    """List available domain packs."""
    for name in list_domains():
        typer.echo(f"{name}: {get_domain(name).config.title}")


@app.command()
def ingest(domain: str, sample: bool = SAMPLE) -> None:
    """Download (or load the sample of) raw data for DOMAIN."""
    from insightpilot.pipeline.ingest import run_ingest

    report = run_ingest(get_domain(domain), sample=sample)
    for t in report.tables:
        typer.echo(f"  {t.table:<28} {t.rows:>10,} rows  {t.status}  {t.detail}")


@app.command()
def transform(domain: str, docs: bool = True) -> None:
    """Build dbt models and run dbt tests for DOMAIN."""
    from insightpilot.pipeline.transform import run_transform

    res = run_transform(get_domain(domain), docs=docs)
    typer.echo(f"dbt build ok: {res.passed} nodes passed, {res.failed} failed")


@app.command()
def train(domain: str) -> None:
    """Backtest and forecast every target, and run anomaly detection, for DOMAIN."""
    from insightpilot.pipeline.train import run_train

    summary = run_train(get_domain(domain))
    for res in summary.forecasts:
        mae = dict(zip(res.metrics["model"], res.metrics["mae"].astype(float), strict=True))
        typer.echo(
            f"  {res.target_id:<28} selected={res.selected_model:<13} "
            f"MAE={mae[res.selected_model]:.4g} baseline MAE={mae['SeasonalNaive']:.4g}"
        )
    recent = int(summary.anomalies["is_recent"].sum()) if len(summary.anomalies) else 0
    typer.echo(f"  anomalies flagged: {len(summary.anomalies)} ({recent} recent)")


@app.command()
def export(domain: str) -> None:
    """Write the compact read-only app database for DOMAIN."""
    from insightpilot.pipeline.export import run_export

    path = run_export(get_domain(domain))
    typer.echo(f"  wrote {path.parent / 'tables'} and {path.name}")


@app.command("run-all")
def run_all(domain: str, sample: bool = SAMPLE) -> None:
    """ingest -> transform -> train -> export -> index -> brief for DOMAIN."""
    ingest(domain, sample=sample)
    transform(domain, docs=True)
    train(domain)
    export(domain)


if __name__ == "__main__":
    app()
