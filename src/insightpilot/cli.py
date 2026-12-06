"""Command-line entry point."""

import typer

from insightpilot import __version__

app = typer.Typer(help="InsightPilot pipeline and tooling.", no_args_is_help=True)


@app.callback()
def main() -> None:
    """InsightPilot: ingest, transform, train, evaluate and report on a domain pack."""


@app.command()
def version() -> None:
    """Print the installed version."""
    typer.echo(__version__)


if __name__ == "__main__":
    app()
