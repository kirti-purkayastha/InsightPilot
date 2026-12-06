"""Execution-accuracy comparison of a predicted result set against the gold result set.

A prediction is correct when it has the same number of rows and every gold column can be
matched to a distinct predicted column holding the same values (extra predicted columns and
different column names/order are allowed). Rows are compared as sorted tuples unless the
question is ``ordered``. Numbers match within a small tolerance; dates/timestamps at
midnight compare equal; NULLs only match NULLs."""

from __future__ import annotations

import datetime as dt
import itertools
import math
from typing import Any

import pandas as pd

ABS_TOL = 1e-6
REL_TOL = 1e-4
MAX_MAPPINGS = 5000


def normalise(value: Any) -> Any:
    """Canonical comparable form of one cell."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if value is pd.NaT:
        return None
    if isinstance(value, pd.Timestamp):
        value = value.to_pydatetime()
    if isinstance(value, dt.datetime):
        return value.date().isoformat() if value.time() == dt.time() else value.isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, bool):
        return value
    if hasattr(value, "item"):  # numpy scalar
        value = value.item()
    if isinstance(value, int | float):
        return float(value)
    return str(value).strip()


def values_equal(a: Any, b: Any) -> bool:
    """Equality with numeric tolerance."""
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=REL_TOL, abs_tol=ABS_TOL)
    return bool(a == b)


def _sort_key(row: tuple[Any, ...]) -> tuple[tuple[int, str], ...]:
    return tuple(
        (0, "") if v is None else (1, f"{v:.6g}" if isinstance(v, float) else str(v)) for v in row
    )


def _column(frame: pd.DataFrame, i: int) -> list[Any]:
    return [normalise(v) for v in frame.iloc[:, i].tolist()]


def _multiset_equal(a: list[Any], b: list[Any]) -> bool:
    key = lambda v: _sort_key((v,))  # noqa: E731
    return all(
        values_equal(x, y) for x, y in zip(sorted(a, key=key), sorted(b, key=key), strict=True)
    )


def _rows_equal(gold: list[tuple[Any, ...]], pred: list[tuple[Any, ...]], ordered: bool) -> bool:
    if not ordered:
        gold, pred = sorted(gold, key=_sort_key), sorted(pred, key=_sort_key)
    return all(
        all(values_equal(g, p) for g, p in zip(gr, pr, strict=True))
        for gr, pr in zip(gold, pred, strict=True)
    )


def results_match(gold: pd.DataFrame, pred: pd.DataFrame, ordered: bool = False) -> bool:
    """True if ``pred`` answers the question the same way ``gold`` does."""
    if len(gold) != len(pred):
        return False
    if len(gold) == 0:
        return True  # both empty: the question has no rows to compare
    if pred.shape[1] < gold.shape[1]:
        return False
    gold_cols = [_column(gold, i) for i in range(gold.shape[1])]
    pred_cols = [_column(pred, j) for j in range(pred.shape[1])]
    candidates = [
        [j for j, pc in enumerate(pred_cols) if _multiset_equal(gc, pc)] for gc in gold_cols
    ]
    if any(not c for c in candidates):
        return False
    for n, mapping in enumerate(itertools.product(*candidates)):
        if n >= MAX_MAPPINGS:
            break
        if len(set(mapping)) != len(mapping):
            continue
        gold_rows = list(zip(*gold_cols, strict=True))
        pred_rows = list(zip(*(pred_cols[j] for j in mapping), strict=True))
        if _rows_equal(gold_rows, pred_rows, ordered):
            return True
    return False
