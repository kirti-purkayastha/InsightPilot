"""Execute validated SQL with a timeout on a read-only connection."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import duckdb
import pandas as pd

from insightpilot.nl2sql.validator import ValidatedSQL


class QueryTimeoutError(TimeoutError):
    """The query exceeded the configured timeout and was interrupted."""


class QueryExecutionError(RuntimeError):
    """DuckDB rejected the query (e.g. unknown column)."""


@dataclass
class QueryResult:
    """Result rows (at most ``row_limit``) and execution facts."""

    frame: pd.DataFrame
    truncated: bool
    elapsed_s: float


def execute(
    con: duckdb.DuckDBPyConnection, query: ValidatedSQL, timeout_s: float = 10.0
) -> QueryResult:
    """Run ``query`` on a fresh cursor; interrupt it if it runs longer than ``timeout_s``."""
    cursor = con.cursor()
    timed_out = threading.Event()

    def _interrupt() -> None:
        timed_out.set()
        cursor.interrupt()

    timer = threading.Timer(timeout_s, _interrupt)
    start = time.perf_counter()
    timer.start()
    try:
        frame = cursor.execute(query.limited_sql).df()
    except duckdb.Error as exc:
        if timed_out.is_set():
            raise QueryTimeoutError(f"Query exceeded {timeout_s:g}s and was stopped.") from exc
        raise QueryExecutionError(str(exc).splitlines()[0]) from exc
    finally:
        timer.cancel()
        cursor.close()
    truncated = len(frame) > query.row_limit
    return QueryResult(frame.head(query.row_limit), truncated, time.perf_counter() - start)
