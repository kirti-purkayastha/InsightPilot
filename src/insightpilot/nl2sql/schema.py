"""Build the schema context given to the LLM, automatically, from the dbt docs exported with
the app tables (``_schema_docs``) plus a light data profile (row counts, ranges, values)."""

from __future__ import annotations

import duckdb

MAX_LISTED_VALUES = 12


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def build_schema_context(con: duckdb.DuckDBPyConnection, tables: list[str]) -> str:
    """Describe each allowlisted table: description, columns with types and docs, and for
    each column either its value range (dates/numbers) or its distinct values (low-cardinality
    text). Profiling makes the model use real category spellings ('MAH', 'Fatal', ...)."""
    docs = con.execute(
        """select table_name, column_name, data_type, table_description, column_description
           from _schema_docs order by table_name, ordinal_position"""
    ).fetchall()
    by_table: dict[str, list[tuple[str, str, str, str]]] = {}
    for table, column, dtype, tdesc, cdesc in docs:
        by_table.setdefault(table, []).append((column, dtype, tdesc or "", cdesc or ""))
    blocks = []
    for table in tables:
        cols = by_table.get(table)
        if not cols:
            continue
        n_rows = con.execute(f"select count(*) from {_quote(table)}").fetchall()[0][0]
        lines = [f"TABLE {table} ({n_rows:,} rows): {cols[0][2]}".rstrip(": ")]
        for column, dtype, _, cdesc in cols:
            lines.append(f"  - {column} {dtype}: {cdesc}{_profile(con, table, column, dtype)}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _profile(con: duckdb.DuckDBPyConnection, table: str, column: str, dtype: str) -> str:
    t, c = _quote(table), _quote(column)
    upper = dtype.upper()
    if upper.startswith(("DATE", "TIMESTAMP")):
        lo, hi = con.execute(f"select min({c}), max({c}) from {t}").fetchall()[0]
        return f" [range {lo} to {hi}]" if lo is not None else ""
    if upper == "VARCHAR":
        n = con.execute(f"select count(distinct {c}) from {t}").fetchall()[0][0]
        if 0 < n <= MAX_LISTED_VALUES:
            values = [
                r[0]
                for r in con.execute(
                    f"select {c} from {t} where {c} is not null "
                    "group by 1 order by count(*) desc, 1"
                ).fetchall()
            ]
            return " [values: " + ", ".join(repr(_short(v)) for v in values) + "]"
        if n:
            return f" [{n:,} distinct values]"
    return ""


def _short(value: object, limit: int = 60) -> object:
    """Truncate long category values (e.g. descriptions) so the prompt stays compact."""
    text = str(value)
    return text if len(text) <= limit else text[: limit - 3] + "..."
