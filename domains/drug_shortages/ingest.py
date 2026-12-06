"""Ingest for the ``drug_shortages`` pack.

Sources
-------
1. Canada Vigilance adverse reaction data extract (open.canada.ca ZIP, Open Government Licence).
2. Statistics Canada population estimates on July 1 by age and gender (table 17-10-0005-01,
   Statistics Canada Open Licence), for reports per 100,000 people.
3. Health Product Shortages Canada reports: manual CSV drop in ``data/drug_shortages/raw/manual``
   or the authenticated API (``HPS_EMAIL``/``HPS_PASSWORD``). Automated access from cloud
   runners is blocked by a Cloudflare challenge, so nothing here tries to get around it.
   With no data, an empty table with the canonical schema is written and the app says so.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import zipfile
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Any

import pyarrow as pa

from insightpilot.core.logging import get_logger
from insightpilot.ingest.base import BaseIngestor
from insightpilot.ingest.formats import dollar_file_to_arrow
from insightpilot.ingest.http import download_if_changed, get_json, with_retries

log = get_logger(__name__)

# Column layouts verified against the named-field Canada Vigilance JSON API (see data_card.md).
REPORT_COLS = [
    "report_id", "report_no", "version_no", "date_received", "date_int_received", "mah_no",
    "report_type_code", "report_type_eng", "report_type_fr", "gender_code", "gender_eng",
    "gender_fr", "age", "age_y", "age_unit_eng", "age_unit_fr", "outcome_code", "outcome_eng",
    "outcome_fr", "weight", "weight_unit_eng", "weight_unit_fr", "height", "height_unit_eng",
    "height_unit_fr", "seriousness_code", "seriousness_eng", "seriousness_fr", "death",
    "disability", "congenital_anomaly", "life_threatening", "hosp_required",
    "other_medically_imp_cond", "reporter_type_eng", "reporter_type_fr", "source_code",
    "source_eng", "source_fr", "e2b_imp_safetyreport_id", "authority_numb", "company_numb",
]  # fmt: skip
REPORT_KEEP = [
    "report_id", "report_no", "version_no", "date_received", "date_int_received",
    "report_type_eng", "gender_eng", "age_y", "outcome_eng", "seriousness_eng", "death",
    "disability", "congenital_anomaly", "life_threatening", "hosp_required",
    "other_medically_imp_cond", "reporter_type_eng", "source_eng",
]  # fmt: skip
REACTION_COLS = [
    "reaction_id", "report_id", "duration", "duration_unit_eng", "duration_unit_fr",
    "pt_name_eng", "pt_name_fr", "soc_name_eng", "soc_name_fr", "meddra_version",
]  # fmt: skip
REACTION_KEEP = ["reaction_id", "report_id", "pt_name_eng", "soc_name_eng", "meddra_version"]
REPORT_DRUG_COLS = [
    "report_drug_id", "report_id", "drug_product_id", "drug_name", "drug_involvement_eng",
    "drug_involvement_fr", "route_admin_eng", "route_admin_fr", "unit_dose_qty", "dose_unit_eng",
    "dose_unit_fr", "frequency", "freq_time", "frequency_time_eng", "frequency_time_fr",
    "freq_time_unit_eng", "freq_time_unit_fr", "therapy_duration", "therapy_duration_unit_eng",
    "therapy_duration_unit_fr", "dosage_form_eng", "dosage_form_fr",
]  # fmt: skip
REPORT_DRUG_KEEP = [
    "report_drug_id", "report_id", "drug_product_id", "drug_name", "drug_involvement_eng",
    "route_admin_eng", "dosage_form_eng",
]  # fmt: skip
INGREDIENT_COLS = [
    "drug_product_ingredient_id", "drug_product_id", "drug_name", "active_ingredient_id",
    "active_ingredient_name",
]  # fmt: skip
LINK_COLS = ["report_link_id", "report_id", "record_type_eng", "record_type_fr", "report_link_no"]

CV_FILES: dict[str, tuple[str, list[str], list[str] | None]] = {
    "cv_reports": ("reports.txt", REPORT_COLS, REPORT_KEEP),
    "cv_reactions": ("reactions.txt", REACTION_COLS, REACTION_KEEP),
    "cv_report_drugs": ("report_drug.txt", REPORT_DRUG_COLS, REPORT_DRUG_KEEP),
    "cv_drug_ingredients": ("drug_product_ingredients.txt", INGREDIENT_COLS, None),
    "cv_report_links": ("report_links.txt", LINK_COLS, ["report_id", "record_type_eng"]),
}

# Canonical shortage schema; upstream field names are mapped via aliases.
SHORTAGE_FIELDS: dict[str, list[str]] = {
    "report_id": ["report_id", "id", "report_no", "report_number"],
    "report_type": ["type", "report_type", "type_label"],
    "status": ["status", "shortage_status", "status_label"],
    "brand_name": ["brand_name", "drug_name", "en_drug_brand_name", "product_name"],
    "common_name": ["common_name", "drug_common_name", "en_drug_common_name", "ingredients"],
    "company_name": ["company_name", "company", "manufacturer"],
    "din": ["din", "drug_identification_number"],
    "atc_code": ["atc_code", "atc_number", "atc"],
    "dosage_form": ["dosage_form", "dosage_forms", "form"],
    "strength": ["strength", "drug_strength"],
    "reason": ["reason", "shortage_reason", "reason_for_shortage", "discontinuation_reason"],
    "anticipated_start_date": ["anticipated_start_date", "anticipated_discontinuation_date"],
    "actual_start_date": ["actual_start_date", "actual_discontinuation_date", "start_date"],
    "estimated_end_date": ["estimated_end_date", "expected_end_date"],
    "actual_end_date": ["actual_end_date", "end_date"],
    "updated_date": ["updated_date", "last_updated", "date_updated"],
    "tier_3": ["tier_3", "tier3"],
}


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def normalise_shortage_records(records: Iterable[dict[str, Any]]) -> tuple[pa.Table, list[str]]:
    """Map raw shortage records (CSV rows or flattened API objects) to the canonical schema.

    Returns the table and the list of upstream columns that matched no canonical field
    (logged so a schema change upstream is visible rather than silently dropped).
    """
    rows = [{_norm(k): v for k, v in r.items()} for r in records]
    seen = {k for r in rows for k in r}
    mapping: dict[str, str] = {}
    for field, aliases in SHORTAGE_FIELDS.items():
        for alias in aliases:
            if alias in seen:
                mapping[field] = alias
                break
    unmapped = sorted(seen - set(mapping.values()))
    data: dict[str, list[str | None]] = {f: [] for f in SHORTAGE_FIELDS}
    for r in rows:
        for field in SHORTAGE_FIELDS:
            value = r.get(mapping[field]) if field in mapping else None
            text = _scalar_text(value)
            data[field].append(text)
    table = pa.table({f: pa.array(v, type=pa.string()) for f, v in data.items()})
    return table, unmapped


def _scalar_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, dict):  # API objects such as {"en_name": ..., "fr_name": ...}
        for key in ("en_name", "en", "name", "label", "value"):
            if key in value:
                return _scalar_text(value[key])
        return None
    if isinstance(value, list):
        parts = [p for p in (_scalar_text(v) for v in value) if p]
        return "; ".join(parts) or None
    text = str(value).strip()
    return text or None


def coordinate(geography: int, gender: int, age: int) -> str:
    """Statistics Canada WDS member coordinate (10 dimensions, unused ones 0)."""
    return f"{geography}.{gender}.{age}.0.0.0.0.0.0.0"


def population_table(payload: list[dict[str, Any]], spec: dict[str, Any]) -> pa.Table:
    """Flatten a WDS ``getDataFromCubePidCoordAndLatestNPeriods`` response.

    Age bands are mapped to the report age groups; bands that share a label (18-24 and 25-44)
    are kept as separate rows and summed in dbt."""
    genders = {int(k): v for k, v in spec["genders"].items()}
    ages = {int(k): v for k, v in spec["age_groups"].items()}
    rows: dict[str, list[Any]] = {
        k: [] for k in ("year", "gender", "age_group", "age_member", "population")
    }
    for item in payload:
        if item.get("status") != "SUCCESS":
            raise ValueError(f"Statistics Canada request failed: {item.get('object')}")
        obj = item["object"]
        _, gender, age = (int(x) for x in obj["coordinate"].split(".")[:3])
        for point in obj["vectorDataPoint"]:
            if point.get("value") is None:
                continue
            rows["year"].append(int(point["refPer"][:4]))
            rows["gender"].append(genders[gender])
            rows["age_group"].append(ages[age])
            rows["age_member"].append(age)
            rows["population"].append(int(point["value"]))
    return pa.table(rows)


class DrugShortagesIngestor(BaseIngestor):
    """Canada Vigilance extract + (optional) shortage reports."""

    def fetch_live(self) -> None:
        zip_path = self.paths.cache_dir / "cv_extract.zip"
        changed = download_if_changed(self.client(), self.params["cv_extract_url"], zip_path)
        self.report.extra["cv_zip_changed"] = changed
        self._land_cv(zip_path, source=self.params["cv_extract_url"])
        self._land_population(sample=False)
        self._land_shortages()

    def fetch_sample(self) -> None:
        self._land_cv(self.sample_dir / "cv_extract_sample.zip", source="sample (real rows)")
        self._land_population(sample=True)
        self._land_shortages(allow_api=False)

    # ---- Statistics Canada population -------------------------------------------------
    def _land_population(self, sample: bool) -> None:
        spec = self.params["population"]
        if sample:
            path = self.sample_dir / "statcan_population.json"
            payload = json.loads(path.read_text(encoding="utf-8"))
            source = "sample (recorded real response)"
        else:
            body = [
                {
                    "productId": spec["product_id"],
                    "coordinate": coordinate(spec["geography"], g, a),
                    "latestN": spec["latest_n"],
                }
                for g in spec["genders"]
                for a in spec["age_groups"]
            ]

            def _post() -> Any:
                resp = self.client().post(spec["wds_url"], json=body)
                resp.raise_for_status()
                return resp.json()

            payload = with_retries(_post)
            source = spec["wds_url"]
        self.write_table("statcan_population", population_table(payload, spec), source)

    # ---- Canada Vigilance -------------------------------------------------------------
    def _land_cv(self, zip_path: Path, source: str) -> None:
        with zipfile.ZipFile(zip_path) as zf:
            members = {Path(n).name: n for n in zf.namelist()}
            folder = next(iter(members.values())).split("/")[0]
            extract_date = _extract_date(folder)
            for table, (fname, cols, keep) in CV_FILES.items():
                with zf.open(members[fname]) as fh:
                    arrow = dollar_file_to_arrow(fh, cols, keep)
                self.write_table(table, arrow, source, detail=f"{folder}/{fname}")
        meta = pa.table(
            {
                "extract_name": [folder],
                "extract_date": pa.array([extract_date], type=pa.date32()),
                "source_url": [source],
            }
        )
        self.write_table("cv_extract_meta", meta, source)
        self.report.extra["cv_extract_date"] = extract_date.isoformat()

    # ---- Shortages --------------------------------------------------------------------
    def _land_shortages(self, allow_api: bool = True) -> None:
        records: list[dict[str, Any]] = []
        source = "none"
        manual = sorted(self.manual_dir.glob("*.csv")) if self.manual_dir.exists() else []
        if manual:
            for path in manual:
                records.extend(_read_csv(path))
            source = "manual CSV: " + ", ".join(p.name for p in manual)
        elif allow_api and os.getenv("HPS_EMAIL") and os.getenv("HPS_PASSWORD"):
            records = self._shortages_from_api()
            source = self.params["hps_api_base"]
        table, unmapped = normalise_shortage_records(records)
        if unmapped:
            log.warning("unmapped shortage columns", extra={"columns": ",".join(unmapped)})
        detail = (
            "No shortage data: drop a CSV export in raw/manual/ "
            "(see domains/drug_shortages/README.md)"
            if not records
            else ""
        )
        self.write_table("hps_reports", table, source, detail=detail)

    def _shortages_from_api(self) -> list[dict[str, Any]]:
        """Page through the documented search endpoint (``orderby=id&order=asc``)."""
        base = self.params["hps_api_base"].rstrip("/")
        client = self.client()

        def _login() -> str:
            resp = client.post(
                f"{base}/login",
                data={"email": os.environ["HPS_EMAIL"], "password": os.environ["HPS_PASSWORD"]},
            )
            resp.raise_for_status()
            return resp.headers["auth-token"]

        token = with_retries(_login)
        client.headers["auth-token"] = token
        out: list[dict[str, Any]] = []
        offset, limit = 0, int(self.params.get("hps_page_size", 1000))
        while True:
            page = get_json(
                client,
                f"{base}/search",
                {"orderby": "id", "order": "asc", "offset": offset, "limit": limit},
            )
            out.extend(page.get("data", []))
            if not page.get("remaining"):
                break
            offset += limit
        return out


def _extract_date(folder: str) -> date:
    match = re.search(r"(\d{8})", folder)
    if not match:
        raise ValueError(f"Cannot find extract date in folder name '{folder}'")
    s = match.group(1)
    return date(int(s[:4]), int(s[4:6]), int(s[6:]))


def _read_csv(path: Path) -> list[dict[str, Any]]:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig", errors="replace")
    return list(csv.DictReader(io.StringIO(text)))
