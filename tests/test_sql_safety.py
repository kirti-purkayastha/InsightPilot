"""The SQL safety gate: everything an LLM writes must pass here before it runs."""

from __future__ import annotations

import time

import duckdb
import pytest

from insightpilot.nl2sql.executor import QueryExecutionError, QueryTimeoutError, execute
from insightpilot.nl2sql.validator import UnsafeSQLError, ValidatedSQL, validate_sql

ALLOWED = ["sales", "dim_region"]

UNSAFE = {
    "drop": "DROP TABLE sales",
    "delete": "DELETE FROM sales",
    "update": "UPDATE sales SET amount = 0",
    "insert": "INSERT INTO sales VALUES (1)",
    "create": "CREATE TABLE x AS SELECT * FROM sales",
    "alter": "ALTER TABLE sales ADD COLUMN y INT",
    "multi_statement": "SELECT * FROM sales; DROP TABLE sales",
    "multi_select": "SELECT 1; SELECT 2",
    "attach": "ATTACH 'evil.db'",
    "copy_out": "COPY sales TO 'out.csv'",
    "pragma": "PRAGMA database_list",
    "set": "SET threads = 1",
    "install": "INSTALL httpfs",
    "select_into": "SELECT * INTO t FROM sales",
    "not_allowlisted": "SELECT * FROM secrets",
    "join_not_allowlisted": "SELECT * FROM sales JOIN secrets USING (id)",
    "subquery_not_allowlisted": "SELECT * FROM sales WHERE id IN (SELECT id FROM secrets)",
    "information_schema": "SELECT * FROM information_schema.tables",
    "catalog_qualified": "SELECT * FROM other_db.main.sales",
    "read_csv": "SELECT * FROM read_csv('/etc/passwd')",
    "read_parquet": "SELECT * FROM read_parquet('x.parquet')",
    "file_path_table": "SELECT * FROM 'data.csv'",
    "glob": "SELECT * FROM glob('*')",
    "getenv": "SELECT getenv('HOME')",
    "duckdb_tables": "SELECT * FROM duckdb_tables()",
    "current_setting": "SELECT current_setting('threads')",
    "empty": "   ",
    "garbage": "SELEC FROM WHERE",
}


@pytest.mark.parametrize("sql", UNSAFE.values(), ids=UNSAFE.keys())
def test_unsafe_sql_is_rejected(sql: str) -> None:
    with pytest.raises(UnsafeSQLError):
        validate_sql(sql, ALLOWED)


@pytest.mark.parametrize(
    "sql",
    [
        "select * from sales",
        "SELECT region, sum(amount) AS total FROM sales JOIN dim_region USING (id) GROUP BY 1",
        "with t as (select * from sales) select count(*) from t",
        "select * from main.sales",
        "select 1 as x union all select 2",
        "select * from sales;",
    ],
)
def test_safe_sql_passes_and_is_limited(sql: str) -> None:
    v = validate_sql(sql, ALLOWED, row_limit=10)
    assert v.limited_sql.endswith("LIMIT 11")
    assert set(v.tables) <= set(ALLOWED)


def test_cte_name_shadowing_does_not_bypass_allowlist() -> None:
    with pytest.raises(UnsafeSQLError):
        validate_sql("with x as (select * from secrets) select * from x", ALLOWED)


@pytest.fixture
def con() -> duckdb.DuckDBPyConnection:
    c = duckdb.connect()
    c.execute("create table sales as select range as id, range * 1.5 as amount from range(100)")
    return c


def test_execute_enforces_row_limit(con: duckdb.DuckDBPyConnection) -> None:
    res = execute(con, validate_sql("select * from sales", ["sales"], row_limit=10))
    assert len(res.frame) == 10 and res.truncated
    res = execute(con, validate_sql("select * from sales where id < 5", ["sales"], row_limit=10))
    assert len(res.frame) == 5 and not res.truncated


def test_execute_reports_sql_errors(con: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(QueryExecutionError):
        execute(con, validate_sql("select no_such_column from sales", ["sales"]))


def test_execute_times_out(con: duckdb.DuckDBPyConnection) -> None:
    # Built directly (range() is blocked by the validator) to get a reliably slow query.
    sql = "select count(*) from range(1000000000000) t(x) where x * x = -1"
    slow = ValidatedSQL(sql, sql, (), 10)
    start = time.perf_counter()
    with pytest.raises(QueryTimeoutError):
        execute(con, slow, timeout_s=0.2)
    assert time.perf_counter() - start < 10
