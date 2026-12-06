"""Ingest for the ``bc_surgery`` pack: BC surgical wait times and BC Stats population.

Sources (both BC Data Catalogue, Open Government Licence - British Columbia)
-------------------------------------------------------------------------------
1. *BC Surgical Wait Times*: three XLSX files: historical quarterly, historical annual and the
   current fiscal year's interim quarterly file. Files are located through the catalogue's
   CKAN API by resource name, so a new interim upload is picked up without a config change.
2. *BC Sub-Provincial Population Estimates and Projections*: the health authority CSV.

Values below 5 are published as the text ``<5``; the raw tables keep counts as text and dbt
turns them into ``NULL`` plus a ``*_suppressed`` flag, so nothing is guessed.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa

from insightpilot.core.logging import get_logger
from insightpilot.ingest.base import BaseIngestor
from insightpilot.ingest.http import download_if_changed, get_json

log = get_logger(__name__)

SWT_COLUMNS = [
    "fiscal_year", "quarter", "health_authority", "hospital_name", "procedure_group",
    "waiting", "completed", "percentile_comp_50th", "percentile_comp_90th",
]  # fmt: skip
SWT_FILES = {
    # table -> (resource-name pattern, pattern that must NOT match)
    "swt_quarterly": (r"quarterly", r"interim"),
    "swt_annual": (r"annual", r"interim"),
    "swt_interim": (r"interim", None),
}
POP_COLUMNS = {"Region.Name": "region_name", "Year": "year", "Type": "type",
               "Gender": "gender", "Total": "population"}  # fmt: skip


def pick_resource(
    resources: list[dict[str, Any]], include: str, exclude: str | None
) -> dict[str, Any]:
    """The most recently modified resource whose name matches ``include`` (not ``exclude``)."""
    matches = [
        r
        for r in resources
        if re.search(include, r.get("name", ""), re.I)
        and not (exclude and re.search(exclude, r.get("name", ""), re.I))
        and str(r.get("format", "")).lower() in {"xlsx", "csv"}
    ]
    if not matches:
        names = [r.get("name") for r in resources]
        raise ValueError(f"No resource matching {include!r} (excluding {exclude!r}) in {names}")
    return max(matches, key=lambda r: str(r.get("last_modified") or r.get("created") or ""))


def swt_frame(df: pd.DataFrame, source_name: str) -> pa.Table:
    """Validate and normalise a surgical wait times sheet. Counts stay text (``<5``)."""
    df = df.rename(columns=lambda c: str(c).strip().lower())
    if "quarter" not in df.columns:
        df["quarter"] = None  # the annual file has no quarter
    missing = set(SWT_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"{source_name}: missing columns {sorted(missing)}")
    out = pd.DataFrame(
        {c: df[c].astype("string").str.strip() for c in SWT_COLUMNS[:7]}
        | {c: pd.to_numeric(df[c], errors="coerce") for c in SWT_COLUMNS[7:]}
    )
    out = out[out["fiscal_year"].notna()]
    out["source_file"] = source_name
    return pa.Table.from_pandas(out, preserve_index=False)


def population_frame(df: pd.DataFrame) -> pa.Table:
    """Health authority population: totals only (single-year ages are not needed)."""
    missing = set(POP_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"population CSV: missing columns {sorted(missing)}")
    out = df[list(POP_COLUMNS)].rename(columns=POP_COLUMNS)
    out = out.astype({"region_name": "string", "type": "string", "gender": "string"})
    out["year"] = out["year"].astype("int64")
    out["population"] = out["population"].astype("int64")
    return pa.Table.from_pandas(out, preserve_index=False)


def read_xlsx(path: Path) -> pd.DataFrame:
    """Read the first sheet of an XLSX file as text (python-calamine: fast, no Excel)."""
    return pd.read_excel(path, engine="calamine", dtype=str)


class BcSurgeryIngestor(BaseIngestor):
    """BC Surgical Wait Times (3 XLSX files) and health authority population (CSV)."""

    def _package(self, package_id: str) -> dict[str, Any]:
        url = self.params["ckan_api"]
        result: dict[str, Any] = get_json(self.client(), url, {"id": package_id})["result"]
        return result

    def fetch_live(self) -> None:
        downloads = self.paths.cache_dir
        resources = self._package(self.params["swt_package"])["resources"]
        for table, (include, exclude) in SWT_FILES.items():
            res = pick_resource(resources, include, exclude)
            dest = downloads / f"{table}.xlsx"
            download_if_changed(self.client(), res["url"], dest)
            detail = f"{res['name']} (modified {res.get('last_modified') or 'unknown'})"
            self.write_table(table, swt_frame(read_xlsx(dest), res["name"]), res["url"], detail)
        pop = pick_resource(
            self._package(self.params["population_package"])["resources"],
            self.params["population_resource"],
            None,
        )
        dest = downloads / "ha_population.csv"
        download_if_changed(self.client(), pop["url"], dest)
        self.write_table(
            "ha_population",
            population_frame(pd.read_csv(dest)),
            pop["url"],
            f"{pop['name']} (modified {pop.get('last_modified') or 'unknown'})",
        )

    def fetch_sample(self) -> None:
        for table in SWT_FILES:
            path = self.sample_dir / f"{table}.csv.gz"
            df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])
            self.write_table(
                table,
                swt_frame(df, str(df["source_file"].iloc[0])),
                "sample (real subset of the published file)",
            )
        pop = pd.read_csv(self.sample_dir / "ha_population.csv.gz")
        self.write_table("ha_population", population_frame(pop), "sample (real published file)")
