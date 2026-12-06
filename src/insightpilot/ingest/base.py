"""Base class every domain ingestor implements.

An ingestor lands raw tables as Parquet in ``data/<domain>/raw/<table>.parquet`` and writes a
``_manifest.json`` describing provenance (source, rows, fetch time, whether it is a sample).
dbt reads those files as sources, so ingestors never touch the warehouse directly.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pyarrow as pa
import pyarrow.parquet as pq

from insightpilot.core.logging import get_logger

if TYPE_CHECKING:
    import httpx

    from insightpilot.core.config import DomainConfig
    from insightpilot.core.paths import DomainPaths

log = get_logger(__name__)


@dataclass
class TableResult:
    """Outcome of landing one raw table."""

    table: str
    rows: int
    source: str
    status: str = "ok"  # ok | empty | skipped
    detail: str = ""


@dataclass
class IngestReport:
    """Summary of an ingest run, persisted as the raw manifest."""

    domain: str
    mode: str  # live | sample
    started_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))
    tables: list[TableResult] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def add(self, result: TableResult) -> None:
        """Record a table result and log it."""
        self.tables.append(result)
        log.info(
            "landed table",
            extra={"table": result.table, "rows": result.rows, "status": result.status},
        )

    def to_json(self) -> str:
        """Serialise to pretty JSON."""
        return json.dumps(asdict(self), indent=2)


class BaseIngestor(ABC):
    """Fetch upstream data for one domain and land it as Parquet.

    Subclasses implement :meth:`fetch_live` and :meth:`fetch_sample`. ``sample`` mode reads the
    small real-data sample shipped in ``domains/<name>/sample/`` and needs no network, which is
    how CI and a fresh clone run end to end.
    """

    def __init__(
        self,
        config: DomainConfig,
        paths: DomainPaths,
        *,
        sample: bool = False,
        client: httpx.Client | None = None,
    ) -> None:
        self.config = config
        self.paths = paths.ensure()
        self.sample = sample
        self._client = client
        self.report = IngestReport(domain=config.name, mode="sample" if sample else "live")

    @property
    def params(self) -> dict[str, Any]:
        """The ``ingest:`` block of the domain config."""
        return self.config.ingest

    @property
    def sample_dir(self) -> Path:
        """Folder holding the shipped sample data."""
        return self.paths.pack_dir / "sample"

    @property
    def manual_dir(self) -> Path:
        """Where users drop files that cannot be downloaded automatically."""
        return self.paths.raw_dir / "manual"

    def client(self) -> httpx.Client:
        """Shared HTTP client (created lazily)."""
        if self._client is None:
            from insightpilot.ingest.http import make_client

            self._client = make_client()
        return self._client

    def run(self) -> IngestReport:
        """Run the ingest and persist the manifest."""
        log.info("ingest start", extra={"domain": self.config.name, "mode": self.report.mode})
        if self.sample:
            self.fetch_sample()
        else:
            self.fetch_live()
        (self.paths.raw_dir / "_manifest.json").write_text(self.report.to_json(), encoding="utf-8")
        return self.report

    @abstractmethod
    def fetch_live(self) -> None:
        """Download from upstream and land all raw tables."""

    @abstractmethod
    def fetch_sample(self) -> None:
        """Land all raw tables from the shipped sample (no network)."""

    def write_table(self, name: str, table: pa.Table, source: str, detail: str = "") -> None:
        """Atomically write ``table`` to ``raw/<name>.parquet`` and record it."""
        target = self.paths.raw_dir / f"{name}.parquet"
        tmp = target.with_suffix(".parquet.tmp")
        pq.write_table(table, tmp, compression="zstd")
        tmp.replace(target)
        status = "ok" if table.num_rows else "empty"
        self.report.add(TableResult(name, table.num_rows, source, status, detail))
