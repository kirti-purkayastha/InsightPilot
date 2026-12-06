"""Materialise and open the app's read-only DuckDB from the published Parquet tables."""

from __future__ import annotations

import hashlib
import json

import duckdb

from insightpilot.core.logging import get_logger
from insightpilot.core.paths import DomainPaths

log = get_logger(__name__)


class ArtifactsMissingError(FileNotFoundError):
    """Raised when a domain has no published app tables yet."""


def manifest_fingerprint(paths: DomainPaths) -> str:
    """Short hash identifying the current published artifacts."""
    if not paths.app_manifest.exists():
        raise ArtifactsMissingError(
            f"No published tables for '{paths.domain}'. Run `make all DOMAIN={paths.domain}` "
            "or `insightpilot run-all <domain> --sample`."
        )
    return hashlib.sha256(paths.app_manifest.read_bytes()).hexdigest()[:16]


def materialise_app_db(paths: DomainPaths) -> str:
    """Build ``data/<domain>/app.duckdb`` from Parquet if it is missing or stale.

    Returns the artifact fingerprint the file was built from.
    """
    fingerprint = manifest_fingerprint(paths)
    stamp = paths.app_db.with_suffix(".fingerprint")
    if paths.app_db.exists() and stamp.exists() and stamp.read_text() == fingerprint:
        return fingerprint
    paths.data_dir.mkdir(parents=True, exist_ok=True)
    tmp = paths.app_db.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    manifest = json.loads(paths.app_manifest.read_text())
    con = duckdb.connect(str(tmp))
    try:
        for entry in manifest["tables"]:
            src = paths.app_tables_dir / f"{entry['table']}.parquet"
            con.execute(f"create table \"{entry['table']}\" as select * from read_parquet('{src}')")
        con.execute("checkpoint")
    finally:
        con.close()
    tmp.replace(paths.app_db)
    stamp.write_text(fingerprint)
    log.info("materialised app db", extra={"domain": paths.domain, "fingerprint": fingerprint})
    return fingerprint


def open_app_db(paths: DomainPaths) -> duckdb.DuckDBPyConnection:
    """Open the app database read-only with external (file/network) access disabled."""
    materialise_app_db(paths)
    con = duckdb.connect(str(paths.app_db), read_only=True)
    con.execute("set enable_external_access = false")
    con.execute("set lock_configuration = true")
    return con
