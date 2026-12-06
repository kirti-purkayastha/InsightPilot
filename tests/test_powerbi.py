"""The Power BI kit can't be opened here, so check it against the exported schemas instead."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import duckdb

from insightpilot.ui.figures import SERIES

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "powerbi" / "bc_surgery"
TABLES = ROOT / "artifacts" / "bc_surgery" / "tables"
DIMS = {
    "DimHealthAuthority": {"health_authority", "level", "sort_order"},
    "DimFiscalYear": {"fiscal_year", "fy_start_year"},
}


def _load_script():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(
        "make_powerbi_queries", ROOT / "scripts" / "make_powerbi_queries.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _schemas() -> dict[str, set[str]]:
    con = duckdb.connect()
    out = {
        p.stem: {r[0] for r in con.execute(f"describe select * from '{p}'").fetchall()}
        for p in TABLES.glob("[!_]*.parquet")
    }
    return {**out, **DIMS}


def _measures(text: str) -> dict[str, str]:
    """Measure name -> body, from ``Name =`` lines at column 0."""
    parts = re.split(r"^([^\s/][^=\n]*?) =", text, flags=re.M)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def test_dax_references_real_columns_and_measures() -> None:
    text = (KIT / "measures.dax").read_text(encoding="utf-8")
    code = "\n".join(line.split("//")[0] for line in text.splitlines())
    measures = _measures(code)
    assert len(measures) >= 25
    schemas = _schemas()
    for table, column in re.findall(r"\b(\w+)\[([^\]]+)\]", code):
        assert table in schemas, f"unknown table {table}"
        assert column in schemas[table], f"unknown column {table}[{column}]"
    for body in measures.values():
        for ref in re.findall(r"(?<![\w\]])\[([^\]]+)\]", body):
            assert ref in measures, f"unknown measure [{ref}]"


def test_dimension_queries_use_real_columns() -> None:
    schemas = _schemas()
    for name in DIMS:
        text = (KIT / f"{name}.pq").read_text(encoding="utf-8")
        for table, cols in re.findall(r"(agg_\w+), \{([^}]*)\}", text):
            for col in re.findall(r'"(\w+)"', cols):
                assert col in schemas[table], f"{name}: {table}[{col}]"


def test_generated_queries_are_current(tmp_path: Path) -> None:
    script = _load_script()
    fresh = script.write_queries("bc_surgery", out_root=tmp_path)
    committed = KIT / "queries"
    assert {p.name for p in fresh} == {p.name for p in committed.glob("*.pq")}
    for p in fresh:
        assert p.read_text(encoding="utf-8") == (committed / p.name).read_text(encoding="utf-8")
        if p.stem != "RepoFolder":
            assert f"\\tables\\{p.stem}.parquet" in p.read_text(encoding="utf-8")
            assert "type any" not in p.read_text(encoding="utf-8")


def test_theme_matches_app_palette() -> None:
    theme = json.loads((ROOT / "powerbi" / "theme" / "insightpilot.json").read_text())
    assert theme["dataColors"] == SERIES
