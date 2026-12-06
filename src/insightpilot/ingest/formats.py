"""Parsers for awkward upstream file formats."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import IO

import pyarrow as pa

SEP = '"$"'


def iter_dollar_records(lines: Iterable[str], n_fields: int) -> Iterator[list[str]]:
    """Parse Health Canada's ``"a"$"b"$"c"`` format into lists of ``n_fields`` strings.

    The format is not real CSV: quotes inside values are not escaped
    (``"VOLTAREN EMULGEL "NOVARTIS""``) and a few values contain line breaks. Records are
    therefore split on the literal ``"$"`` separator, and a line with too few fields is
    joined with the following line(s) until the record is complete. Blank lines are skipped.
    """
    buffer = ""
    for raw in lines:
        line = raw.rstrip("\r\n")
        if not buffer and not line:
            continue
        buffer = f"{buffer}\n{line}" if buffer else line
        if buffer.count(SEP) < n_fields - 1:
            continue
        fields = buffer.split(SEP)
        buffer = ""
        if len(fields) != n_fields:
            raise ValueError(f"Expected {n_fields} fields, got {len(fields)}: {fields[:3]}...")
        fields[0] = fields[0].removeprefix('"')
        fields[-1] = fields[-1].removesuffix('"')
        yield fields
    if buffer:
        raise ValueError(f"Truncated record at end of input: {buffer[:80]!r}")


def dollar_file_to_arrow(
    stream: IO[bytes], columns: list[str], keep: list[str] | None = None, batch_rows: int = 250_000
) -> pa.Table:
    """Read a ``$``-delimited stream into an Arrow table of strings (empty string -> null).

    ``keep`` selects a subset of ``columns`` to keep, saving memory on wide files.
    """
    keep = keep or columns
    idx = [columns.index(c) for c in keep]
    text = (line.decode("utf-8", errors="replace") for line in stream)
    batches: list[pa.RecordBatch] = []
    cols: list[list[str | None]] = [[] for _ in keep]
    for rec in iter_dollar_records(text, len(columns)):
        for out, i in zip(cols, idx, strict=True):
            out.append(rec[i] or None)
        if len(cols[0]) >= batch_rows:
            batches.append(_batch(cols, keep))
            cols = [[] for _ in keep]
    if cols[0] or not batches:
        batches.append(_batch(cols, keep))
    return pa.Table.from_batches(batches)


def _batch(cols: list[list[str | None]], names: list[str]) -> pa.RecordBatch:
    return pa.RecordBatch.from_arrays([pa.array(c, type=pa.string()) for c in cols], names=names)
