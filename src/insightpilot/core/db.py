"""DuckDB connections for the warehouse (pipeline) and the compact app database."""

from __future__ import annotations

import duckdb

from insightpilot.core.paths import DomainPaths


def connect_warehouse(paths: DomainPaths, *, read_only: bool = True) -> duckdb.DuckDBPyConnection:
    """Open the dbt-built warehouse with ``marts`` and ``ml`` on the search path."""
    if not paths.warehouse.exists():
        raise FileNotFoundError(f"{paths.warehouse} not found; run `insightpilot transform` first.")
    con = duckdb.connect(str(paths.warehouse), read_only=read_only)
    if not read_only:
        con.execute("create schema if not exists ml")
    con.execute("set search_path = 'marts,ml,main'")
    return con
