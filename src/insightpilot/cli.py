"""Command-line entry point: ``insightpilot <command> <domain>``."""

from __future__ import annotations

from pathlib import Path

import typer

from insightpilot import __version__
from insightpilot.core.registry import get_domain, list_domains

app = typer.Typer(help="InsightPilot pipeline and tooling.", no_args_is_help=True)
SAMPLE = typer.Option(False, "--sample", help="Use the small real-data sample shipped in the pack.")
RECORDED = typer.Option(None, help="JSON of recorded replies keyed by prompt hash (no live LLM).")
LABEL = typer.Option(None, help="Name of the model/provider in the report.")
MAX_REPAIRS = typer.Option(1, help="Self-repair attempts after a failed query.")
OUT = typer.Option(None, help="Output PDF path (default artifacts/<domain>/brief.pdf).")
AI_FLAG = typer.Option(False, "--ai", help="Let the configured LLM write the summary bullets.")
DOCS_FLAG = typer.Option(False, "--docs", help="Ask the document library instead of the data.")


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


@app.command("fetch-docs")
def fetch_docs(domain: str) -> None:
    """Download the domain's configured source pages into domains/<name>/docs as Markdown."""
    from insightpilot.rag.documents import fetch_documents

    dom = get_domain(domain)
    for path in fetch_documents(dom.paths.docs_dir, dom.config.rag.sources):
        typer.echo(f"  {path.relative_to(dom.paths.root)}")


@app.command()
def index(domain: str) -> None:
    """Chunk and embed the domain's documents into its RAG index (artifacts/<name>/rag)."""
    from insightpilot.rag.index import build_index

    dom = get_domain(domain)
    meta = build_index(dom.paths.docs_dir, dom.paths.rag_dir, dom.config.rag)
    typer.echo(f"  indexed {meta['documents']} documents as {meta['chunks']} chunks")


@app.command()
def ask(domain: str, question: str, docs: bool = DOCS_FLAG) -> None:
    """Ask DOMAIN a question from the terminal (data via NL2SQL, or --docs for RAG)."""
    from insightpilot.core.appdb import materialise_app_db, open_app_db
    from insightpilot.llm.client import LLMClient

    dom = get_domain(domain)
    llm = LLMClient.from_env()
    if docs:
        from insightpilot.rag.answer import answer_question
        from insightpilot.rag.index import Retriever

        rag = answer_question(question, Retriever(dom.paths.rag_dir), llm, dom.config.rag.top_k)
        typer.echo(rag.text)
        for c in rag.citations:
            typer.echo(f"  [{c.number}] {c.title} — {c.source_url}")
        return
    from insightpilot.nl2sql.assistant import DataAssistant

    materialise_app_db(dom.paths)
    answer = DataAssistant(dom.config, open_app_db(dom.paths), llm).ask(question)
    typer.echo(f"SQL:\n{answer.query.sql}\n")
    if answer.frame is not None:
        typer.echo(answer.frame.to_string(index=False, max_rows=30))
    if answer.query.error:
        typer.echo(f"Error: {answer.query.error}")
    if answer.explanation:
        typer.echo(f"\n{answer.explanation}")


@app.command("eval")
def eval_cmd(
    domain: str,
    recorded: Path | None = RECORDED,
    label: str | None = LABEL,
    max_repairs: int = MAX_REPAIRS,
) -> None:
    """Run the NL2SQL golden-question eval and the retrieval eval; update evals/results.md."""
    from insightpilot.core.appdb import materialise_app_db, open_app_db
    from insightpilot.evals.nl2sql_eval import load_questions, run_eval
    from insightpilot.evals.rag_eval import hit_rate, load_rag_questions, mrr, run_retrieval_eval
    from insightpilot.evals.recorded import RecordedCompletion
    from insightpilot.evals.report import render_markdown, save_run
    from insightpilot.llm.client import LLMClient
    from insightpilot.llm.providers import ProviderConfig
    from insightpilot.rag.index import Retriever

    dom = get_domain(domain)
    materialise_app_db(dom.paths)
    con = open_app_db(dom.paths)
    replay: RecordedCompletion | None = None
    if recorded is not None:
        replay = RecordedCompletion.from_file(recorded)
        llm = LLMClient([ProviderConfig("recorded", "recorded", None, None)], completion_fn=replay)
    else:
        llm = LLMClient.from_env()
    name = label or (llm.providers[0].model if llm.providers else "no-llm")
    run = run_eval(dom.config, con, load_questions(dom.paths.pack_dir / "eval_questions.yaml"),
                   llm, name, max_repairs)  # fmt: skip
    typer.echo(f"  NL2SQL execution accuracy: {run.accuracy:.0%} {run.counts()}")
    if replay is not None and replay.pending:
        assert recorded is not None
        pending = recorded.with_suffix(".pending.jsonl")
        n = replay.write_pending(pending)
        typer.echo(f"  {n} prompts have no recorded reply yet; wrote {pending}")
    k = dom.config.rag.top_k
    rag_results = run_retrieval_eval(
        Retriever(dom.paths.rag_dir), load_rag_questions(dom.paths.pack_dir / "eval_rag.yaml"), k
    )
    retrieval = {
        "n": len(rag_results), "k": k, "hit_at_1": hit_rate(rag_results, 1),
        "hit_at_k": hit_rate(rag_results, k), "mrr": mrr(rag_results),
        "results": [r.__dict__ for r in rag_results],
    }  # fmt: skip
    typer.echo(f"  retrieval hit@1={retrieval['hit_at_1']:.0%} hit@{k}={retrieval['hit_at_k']:.0%}")
    root = dom.paths.root / "evals"
    save_run(root / "runs", {"domain": domain, "label": name, "nl2sql": run.to_dict(),
                             "retrieval": retrieval})  # fmt: skip
    (root / "results.md").write_text(render_markdown(root / "runs"))
    typer.echo(f"  updated {root / 'results.md'}")


@app.command()
def brief(
    domain: str,
    out: Path | None = OUT,
    ai: bool = AI_FLAG,
) -> None:
    """Build the executive brief PDF for DOMAIN (template summary unless --ai)."""
    from insightpilot.brief.render import build_brief
    from insightpilot.llm.client import LLMClient
    from insightpilot.ui.service import DomainService

    dom = get_domain(domain)
    target = out or dom.paths.root / "artifacts" / domain / "brief.pdf"
    pdf = build_brief(DomainService(dom), LLMClient.from_env() if ai else None, target)
    typer.echo(f"  wrote {target} ({len(pdf) / 1024:.0f} KB)")


@app.command("run-all")
def run_all(domain: str, sample: bool = SAMPLE) -> None:
    """ingest -> transform -> train -> export -> index -> brief for DOMAIN."""
    ingest(domain, sample=sample)
    transform(domain, docs=True)
    train(domain)
    export(domain)
    index(domain)
    brief(domain, out=None, ai=False)


if __name__ == "__main__":
    app()
