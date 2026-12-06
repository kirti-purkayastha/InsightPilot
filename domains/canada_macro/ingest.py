"""Ingest for the ``canada_macro`` pack: Bank of Canada Valet API (no key required).

One request fetches every configured series. The Bank's terms ask clients not to exceed
request limits, so the refresh makes a single call per run.
"""

from __future__ import annotations

import json
from typing import Any

import pyarrow as pa

from insightpilot.ingest.base import BaseIngestor
from insightpilot.ingest.http import get_json


def valet_to_tables(payload: dict[str, Any]) -> tuple[pa.Table, pa.Table]:
    """Convert a Valet ``observations`` response into (observations, series) tables.

    Observations are long-format (``series_id, obs_date, value``); missing or non-numeric
    values are dropped rather than coerced.
    """
    details: dict[str, Any] = payload["seriesDetail"]
    series_ids, dates, values = [], [], []
    for obs in payload["observations"]:
        for sid in details:
            cell = obs.get(sid)
            if not cell or cell.get("v") in (None, ""):
                continue
            try:
                value = float(cell["v"])
            except ValueError:
                continue
            series_ids.append(sid)
            dates.append(obs["d"])
            values.append(value)
    observations = pa.table(
        {
            "series_id": pa.array(series_ids, pa.string()),
            "obs_date": pa.array(dates, pa.string()),
            "value": pa.array(values, pa.float64()),
        }
    )
    series = pa.table(
        {
            "series_id": list(details),
            "label": [d.get("label", "") for d in details.values()],
            "description": [d.get("description", "") for d in details.values()],
            "unit": [d.get("metadata", {}).get("unit", "") for d in details.values()],
            "frequency": [d.get("metadata", {}).get("frequency", "") for d in details.values()],
        }
    )
    return observations, series


class CanadaMacroIngestor(BaseIngestor):
    """Bank of Canada Valet observations for the configured series."""

    def _series(self) -> list[str]:
        return [s["id"] for s in self.params["series"]]

    def fetch_live(self) -> None:
        url = (
            f"{self.params['valet_base'].rstrip('/')}/observations/{','.join(self._series())}/json"
        )
        payload = get_json(self.client(), url, {"start_date": self.params["start_date"]})
        self._land(payload, source=url)

    def fetch_sample(self) -> None:
        path = self.sample_dir / "valet_observations.json"
        self._land(
            json.loads(path.read_text(encoding="utf-8")), source="sample (recorded real response)"
        )

    def _land(self, payload: dict[str, Any], source: str) -> None:
        observations, series = valet_to_tables(payload)
        missing = set(self._series()) - set(series.column("series_id").to_pylist())
        if missing:
            raise ValueError(f"Valet response is missing configured series: {sorted(missing)}")
        groups = {s["id"]: s["group"] for s in self.params["series"]}
        series = series.append_column(
            "series_group", pa.array([groups[s] for s in series.column("series_id").to_pylist()])
        )
        self.write_table("valet_observations", observations, source)
        self.write_table("valet_series", series, source)
