"""Run a domain's ingestor."""

from __future__ import annotations

from insightpilot.core.registry import Domain
from insightpilot.ingest.base import IngestReport


def run_ingest(domain: Domain, *, sample: bool = False) -> IngestReport:
    """Instantiate the domain pack's ingestor and land its raw tables."""
    ingestor_cls = domain.ingestor_class()
    return ingestor_cls(domain.config, domain.paths, sample=sample).run()
