"""Run dbt (build = run + test) and generate docs for one domain."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from insightpilot.core.logging import get_logger
from insightpilot.core.registry import Domain

log = get_logger(__name__)


class TransformError(RuntimeError):
    """Raised when dbt models or tests fail."""


@dataclass
class TransformResult:
    """Counts of dbt node outcomes."""

    passed: int
    failed: int
    target_dir: Path


def dbt_dir(domain: Domain) -> Path:
    """The dbt project folder."""
    return domain.paths.root / "dbt"


def dbt_target_dir(domain: Domain) -> Path:
    """Per-domain dbt target folder (manifest, catalog, docs)."""
    return dbt_dir(domain) / "target" / domain.name


@contextmanager
def _dbt_env(domain: Domain) -> Iterator[None]:
    old = {
        k: os.environ.get(k) for k in ("INSIGHTPILOT_DB", "INSIGHTPILOT_RAW", "DBT_PROFILES_DIR")
    }
    os.environ["INSIGHTPILOT_DB"] = str(domain.paths.warehouse)
    os.environ["INSIGHTPILOT_RAW"] = str(domain.paths.raw_dir)
    os.environ["DBT_PROFILES_DIR"] = str(dbt_dir(domain))
    try:
        yield
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _invoke(domain: Domain, args: list[str]) -> tuple[bool, int, int]:
    """Run dbt in a subprocess (dbt-duckdb keeps connections open in-process) and count
    node outcomes from ``run_results.json``."""
    project = dbt_dir(domain)
    target = dbt_target_dir(domain)
    cmd = [
        sys.executable, "-c", "from dbt.cli.main import cli; cli()", *args,
        "--project-dir", str(project),
        "--profiles-dir", str(project),
        "--target-path", str(target),
        "--log-path", str(project / "logs"),
    ]  # fmt: skip
    proc = subprocess.run(cmd, capture_output=True, text=True, env=os.environ.copy(), check=False)
    passed = failed = 0
    results_file = target / "run_results.json"
    if results_file.exists() and args[0] == "build":
        for node in json.loads(results_file.read_text())["results"]:
            if node["status"] in {"success", "pass"}:
                passed += 1
            elif node["status"] in {"error", "fail"}:
                failed += 1
                log.error(
                    "dbt node failed", extra={"node": node["unique_id"], "detail": node["message"]}
                )
    if proc.returncode != 0 and failed == 0:
        tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-15:])
        raise TransformError(f"dbt {args[0]} failed:\n{tail}")
    return proc.returncode == 0, passed, failed


def run_transform(domain: Domain, *, docs: bool = True) -> TransformResult:
    """``dbt build`` the domain's models (tests included) and optionally ``dbt docs generate``."""
    if not (domain.paths.raw_dir / "_manifest.json").exists():
        raise TransformError(f"No raw data for {domain.name}; run `insightpilot ingest` first.")
    domain.paths.data_dir.mkdir(parents=True, exist_ok=True)
    with _dbt_env(domain):
        ok, passed, failed = _invoke(domain, ["build", "--select", domain.config.dbt_selector])
        log.info("dbt build", extra={"domain": domain.name, "passed": passed, "failed": failed})
        if not ok:
            raise TransformError(f"dbt build failed for {domain.name}: {failed} node(s) failed")
        if docs:
            ok, _, _ = _invoke(domain, ["docs", "generate", "--select", domain.config.dbt_selector])
            if not ok:
                raise TransformError("dbt docs generate failed")
    return TransformResult(passed, failed, dbt_target_dir(domain))
