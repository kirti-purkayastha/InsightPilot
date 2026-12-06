"""SQL safety gate. Everything the LLM writes passes through here before execution.

Checks (any failure raises :class:`UnsafeSQLError` with a user-readable reason):
1. Parses as DuckDB SQL; exactly one statement.
2. The statement is a query (SELECT / WITH / UNION ...), never DDL, DML or commands.
3. Every referenced table is in the domain allowlist (CTE names excepted); no schema or
   catalog prefixes other than ``main``.
4. No table functions or scalar functions that touch files, network, settings or the catalog.
5. A row limit is always enforced by wrapping the query.
The connection itself is also read-only with external access disabled (defence in depth).
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError

_FORBIDDEN_NODES: tuple[type[exp.Expression], ...] = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter,
    exp.Command, exp.Set, exp.Use, exp.Transaction, exp.Commit, exp.Rollback, exp.Copy,
    exp.Pragma, exp.Attach, exp.Detach, exp.Into, exp.LoadData, exp.Describe,
)  # fmt: skip
_FORBIDDEN_FUNCTION_PREFIXES = ("read_", "parquet_", "duckdb_", "pragma_", "sqlite_", "postgres_")
_FORBIDDEN_FUNCTIONS = {
    "glob", "query", "query_table", "getenv", "current_setting", "load", "install",
    "read_csv_auto", "read_json_auto", "iceberg_scan", "delta_scan", "http_get", "system",
    "write_csv", "copy", "export_database", "import_database", "checkpoint",
    "force_checkpoint", "set_config", "which_secret", "ducklake_snapshots",
}  # fmt: skip


class UnsafeSQLError(ValueError):
    """The generated SQL was rejected by the safety gate."""


@dataclass(frozen=True)
class ValidatedSQL:
    """SQL that passed validation, plus the limited form that is actually executed."""

    sql: str
    limited_sql: str
    tables: tuple[str, ...]
    row_limit: int


def _function_name(node: exp.Func) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name).lower()
    return str(node.sql_name()).lower()


def validate_sql(sql: str, allowed_tables: list[str], row_limit: int = 500) -> ValidatedSQL:
    """Validate ``sql`` and return the executable, row-limited version."""
    text = sql.strip().rstrip(";").strip()
    if not text:
        raise UnsafeSQLError("Empty query.")
    try:
        statements = [s for s in sqlglot.parse(text, read="duckdb") if s is not None]
    except ParseError as exc:
        raise UnsafeSQLError(f"Could not parse SQL: {str(exc).splitlines()[0]}") from exc
    if len(statements) != 1:
        raise UnsafeSQLError("Only a single statement is allowed.")
    tree = statements[0]
    if not isinstance(tree, exp.Query):
        raise UnsafeSQLError(f"Only SELECT queries are allowed (got {tree.key.upper()}).")

    for node in tree.walk():
        if isinstance(node, _FORBIDDEN_NODES):
            raise UnsafeSQLError(f"Statement type {node.key.upper()} is not allowed.")
        if isinstance(node, exp.Func):
            name = _function_name(node)
            if name in _FORBIDDEN_FUNCTIONS or name.startswith(_FORBIDDEN_FUNCTION_PREFIXES):
                raise UnsafeSQLError(f"Function {name}() is not allowed.")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    allowed = {t.lower() for t in allowed_tables}
    used: set[str] = set()
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise UnsafeSQLError("Table functions are not allowed in FROM.")
        name = table.name.lower()
        if table.catalog or (table.db and table.db.lower() != "main"):
            raise UnsafeSQLError(f"Qualified table names are not allowed: {table.sql()}")
        if name in cte_names:
            continue
        if name not in allowed:
            listing = ", ".join(sorted(allowed))
            raise UnsafeSQLError(f"Table '{table.name}' is not available. Allowed: {listing}")
        used.add(name)

    clean = tree.sql(dialect="duckdb")
    limited = f"SELECT * FROM ({clean}) AS _q LIMIT {row_limit + 1}"
    return ValidatedSQL(clean, limited, tuple(sorted(used)), row_limit)
