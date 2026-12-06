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


if __name__ == "__main__":
    app()
