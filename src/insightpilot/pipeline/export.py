"""Export the compact, read-only app database: marts + ML outputs + metadata + data dictionary.

The app and the AI assistant only ever read this file, so the deployed app needs no dbt,
no raw data and no model training.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pandas as pd

from insightpilot.core.logging import get_logger
from insightpilot.core.registry import Domain
from insightpilot.pipeline.transform import dbt_target_dir

log = get_logger(__name__)

ML_TABLE_DOCS: dict[str, tuple[str, dict[str, str]]] = {
    "ml_forecasts": (
        "Forward forecasts from the model selected by backtest, with prediction intervals.",
        {
            "target_id": "Forecast target id (see ml_forecast_runs.label).",
            "model": "Model used (the lowest backtest MAE; may be the SeasonalNaive baseline).",
            "ds": "Forecast period (first day of month for monthly targets).",
            "yhat": "Point forecast.",
            "lo80": "Lower bound of the 80% prediction interval.",
            "hi80": "Upper bound of the 80% prediction interval.",
            "lo95": "Lower bound of the 95% prediction interval.",
            "hi95": "Upper bound of the 95% prediction interval.",
        },
    ),
    "ml_forecast_runs": (
        "One row per forecast target: label, unit, selected model and training window.",
        {
            "target_id": "Forecast target id.",
            "label": "Human-readable description of the series.",
            "unit": "Unit of the series.",
            "selected_model": "Model chosen by lowest backtest MAE.",
            "baseline_won": "True when the seasonal-naive baseline beat every model.",
            "n_obs": "Observations used for training.",
            "last_ds": "Last observed period.",
        },
    ),
    "ml_backtest_metrics": (
        "Rolling-origin backtest accuracy per target and model (lower MAE/MASE is better).",
        {
            "target_id": "Forecast target id.",
            "model": "Model name; SeasonalNaive is the baseline.",
            "is_baseline": "True for the seasonal-naive baseline.",
            "mae": "Mean absolute error over all backtest windows.",
            "rmse": "Root mean squared error.",
            "mase": "MAE scaled by the in-sample seasonal-naive MAE (<1 beats that benchmark).",
            "skill_vs_baseline_pct": "Percent MAE reduction vs the baseline (negative = worse).",
            "is_selected": "True for the model used for the forward forecast.",
        },
    ),
    "ml_backtest_predictions": (
        "Every backtest prediction: what each model predicted at each cutoff vs the actual.",
        {
            "target_id": "Forecast target id.",
            "model": "Model name.",
            "cutoff": "Last period of data the model saw.",
            "ds": "Predicted period.",
            "y": "Actual value.",
            "yhat": "Predicted value.",
        },
    ),
    "ml_anomalies": (
        "Unusual observations flagged by STL residuals or robust z-scores, with explanations.",
        {
            "target_id": "Anomaly target id.",
            "series_id": "Series the point belongs to (e.g. an active ingredient or currency).",
            "ds": "Date of the anomalous observation.",
            "y": "Observed value.",
            "expected": "Value expected from trend + seasonality (or the trailing median).",
            "residual": "Observed minus expected.",
            "score": "Robust z-score; |score| above the threshold is flagged.",
            "direction": "spike or drop.",
            "is_recent": "True if within the target's recent lookback window.",
            "explanation": "Plain-English description of the anomaly.",
        },
    ),
    "stat_spc": (
        "Statistical process control (XmR) charts: each point with its centre line, control "
        "limits and any special-cause signal.",
        {
            "target_id": "SPC chart id.",
            "series_id": "Series the point belongs to.",
            "ds": "Period of the observation.",
            "y": "Observed value.",
            "centre": "Centre line (mean of the baseline points).",
            "lcl": "Lower control limit (centre - 3 sigma, floored at 0 for counts).",
            "ucl": "Upper control limit (centre + 3 sigma).",
            "sigma": "Process sigma estimated from the mean moving range / 1.128.",
            "moving_range": "Absolute change from the previous point.",
            "in_baseline": "True if the point was used to compute the limits.",
            "tested": "True if the point was tested for signals (on or after the baseline start).",
            "signal": "True if the point is part of a special-cause signal.",
            "rules": "Comma-separated rules triggered: outside, shift, trend, two_of_three, "
            "hugging.",
            "explanation": "Plain-English description of the signal.",
        },
    ),
    "stat_rates": (
        "Population rates (events per population) with exact Poisson confidence intervals.",
        {
            "target_id": "Rate id.",
            "subset": "Subset the rate is for (e.g. a procedure group, or All).",
            "period": "Period label (e.g. a fiscal year).",
            "group_name": "Group (e.g. a health authority); the reference group is the total.",
            "events": "Event count (numerator).",
            "population": "Population (denominator).",
            "rate": "Events per the rate's unit (e.g. per 100,000).",
            "rate_lo": "Lower bound of the exact confidence interval.",
            "rate_hi": "Upper bound of the exact confidence interval.",
            "is_reference": "True for the reference (total) group.",
        },
    ),
    "stat_rate_tests": (
        "Rate-ratio significance tests: each group vs the rest of the reference group, and vs "
        "its own previous period. Exact conditional test, Holm-adjusted p-values.",
        {
            "target_id": "Rate id.",
            "subset": "Subset the comparison is for.",
            "comparison": "vs_rest (group vs everyone else) or vs_previous (vs prior period).",
            "period": "Period of the group's rate.",
            "group_name": "Group being compared.",
            "compare_to": "What it is compared with.",
            "events": "Group events.",
            "population": "Group population.",
            "rate": "Group rate.",
            "compare_events": "Comparison events.",
            "compare_population": "Comparison population.",
            "compare_rate": "Comparison rate.",
            "rate_ratio": "Group rate / comparison rate.",
            "rr_lo": "Lower bound of the rate-ratio confidence interval.",
            "rr_hi": "Upper bound of the rate-ratio confidence interval.",
            "p_value": "Two-sided exact p-value.",
            "p_adjusted": "Holm-adjusted p-value within the comparison family.",
            "significant": "True if p_adjusted < 0.05.",
            "explanation": "Plain-English summary of the comparison.",
        },
    ),
}


def _dbt_docs(domain: Domain) -> dict[str, tuple[str, dict[str, str]]]:
    manifest_path = dbt_target_dir(domain) / "manifest.json"
    if not manifest_path.exists():
        return {}
    manifest = json.loads(manifest_path.read_text())
    docs: dict[str, tuple[str, dict[str, str]]] = {}
    for node in manifest["nodes"].values():
        if node.get("resource_type") == "model" and node.get("schema") == "marts":
            cols = {c: v.get("description", "") for c, v in node.get("columns", {}).items()}
            docs[node["name"]] = (node.get("description", "").strip(), cols)
    return docs


def run_export(domain: Domain) -> Path:
    """Publish the app tables as Parquet in ``artifacts/<domain>/tables`` plus a manifest.

    Returns the manifest path. The app materialises a local read-only DuckDB from these files
    (see :func:`insightpilot.core.appdb.materialise_app_db`).
    """
    domain.paths.ensure()
    tmp = domain.paths.data_dir / "export.tmp.duckdb"
    tmp.unlink(missing_ok=True)
    docs = {**_dbt_docs(domain), **ML_TABLE_DOCS}

    con = duckdb.connect(str(tmp))
    try:
        con.execute(f"attach '{domain.paths.warehouse}' as wh (read_only)")
        tables = con.execute(
            """select table_schema, table_name from information_schema.tables
               where table_catalog = 'wh' and table_schema in ('marts', 'ml')
               order by table_schema, table_name"""
        ).fetchall()
        keep = domain.config.export_tables
        for schema, name in tables:
            if keep is not None and schema == "marts" and name not in keep:
                continue
            con.execute(f'create table main."{name}" as select * from wh.{schema}."{name}"')
        dictionary = con.execute(
            """select table_name, column_name, data_type, ordinal_position
               from information_schema.columns
               where table_catalog = current_database() and table_schema = 'main'
               order by table_name, ordinal_position"""
        ).df()
        dictionary["table_description"] = dictionary["table_name"].map(
            lambda t: docs.get(t, ("", {}))[0]
        )
        dictionary["column_description"] = [
            docs.get(t, ("", {}))[1].get(c, "")
            for t, c in zip(dictionary["table_name"], dictionary["column_name"], strict=True)
        ]
        con.register("_dict", dictionary)
        con.execute("create table _schema_docs as select * from _dict")
        con.unregister("_dict")
        con.execute("detach wh")
        as_of = con.execute(domain.config.data_as_of_sql).fetchall()[0]
        meta = pd.DataFrame(
            [
                {
                    "domain": domain.name,
                    "title": domain.config.title,
                    "built_at": datetime.now(UTC).replace(tzinfo=None),
                    "data_as_of": as_of[0] if as_of else None,
                    "mode": _ingest_mode(domain),
                }
            ]
        )
        con.register("_meta_df", meta)
        con.execute("create table _meta as select * from _meta_df")
        con.unregister("_meta_df")
        manifest = _write_parquet(con, domain)
    finally:
        con.close()
        tmp.unlink(missing_ok=True)
    return manifest


def _write_parquet(con: duckdb.DuckDBPyConnection, domain: Domain) -> Path:
    out_dir = domain.paths.app_tables_dir
    staging = out_dir.with_name("tables.tmp")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    names = [r[0] for r in con.execute("show tables").fetchall()]
    entries = []
    for name in sorted(names):
        path = staging / f"{name}.parquet"
        con.execute(
            f"copy (select * from \"{name}\") to '{path}' (format parquet, compression zstd)"
        )
        rows = con.execute(f'select count(*) from "{name}"').fetchall()[0][0]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        entries.append(
            {"table": name, "rows": rows, "bytes": path.stat().st_size, "sha256": digest}
        )
    meta = con.execute("select * from _meta").df().iloc[0]
    manifest = {
        "domain": domain.name,
        "built_at": str(meta["built_at"]),
        "data_as_of": str(meta["data_as_of"]),
        "mode": meta["mode"],
        "tables": entries,
    }
    shutil.rmtree(out_dir, ignore_errors=True)
    staging.replace(out_dir)
    domain.paths.app_manifest.write_text(json.dumps(manifest, indent=2) + "\n")
    total = sum(e["bytes"] for e in entries) / 1e6
    log.info(
        "exported app tables",
        extra={"domain": domain.name, "tables": len(entries), "mb": round(total, 2)},
    )
    return domain.paths.app_manifest


def _ingest_mode(domain: Domain) -> str:
    manifest = domain.paths.raw_dir / "_manifest.json"
    if not manifest.exists():
        return "unknown"
    return str(json.loads(manifest.read_text()).get("mode", "unknown"))
