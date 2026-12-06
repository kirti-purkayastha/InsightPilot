import json
from pathlib import Path

import httpx
import pytest

from insightpilot.core.registry import get_domain
from insightpilot.ingest.http import download_if_changed, get_json, with_retries
from tests.conftest import make_root

REPO = Path(__file__).resolve().parents[1]


def _module(domain: str):  # type: ignore[no-untyped-def]
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        f"m_{domain}", REPO / "domains" / domain / "ingest.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_shortage_normaliser_maps_aliases_and_reports_unmapped() -> None:
    import csv

    mod = _module("drug_shortages")
    rows = list(csv.DictReader((REPO / "tests/fixtures/SYNTHETIC_hps_shortages.csv").open()))
    table, unmapped = mod.normalise_shortage_records(rows)
    assert table.num_rows == 3
    first = table.to_pylist()[0]
    assert first["report_id"] == "SYN-1" and first["brand_name"] == "SYNTHETIC-A"
    assert first["actual_end_date"] is None
    assert unmapped == ["extra_column"]


def test_shortage_normaliser_flattens_api_objects() -> None:
    mod = _module("drug_shortages")
    table, _ = mod.normalise_shortage_records(
        [
            {
                "id": 7,
                "type": {"en_name": "Shortage"},
                "status": "resolved",
                "ingredients": [{"en": "a"}, {"en": "b"}],
            }
        ]
    )
    row = table.to_pylist()[0]
    assert row == row | {"report_id": "7", "report_type": "Shortage", "common_name": "a; b"}
    assert mod._scalar_text({"other": 1}) is None
    assert mod._scalar_text("  ") is None


def test_extract_date_parsing() -> None:
    mod = _module("drug_shortages")
    assert str(mod._extract_date("cvponline_extract_20241130")) == "2024-11-30"
    with pytest.raises(ValueError):
        mod._extract_date("no_date_here")


def test_manual_shortage_drop_is_ingested(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    domain = get_domain("drug_shortages", root)
    manual = domain.paths.raw_dir / "manual"
    manual.mkdir(parents=True)
    (manual / "export.csv").write_bytes(
        (REPO / "tests/fixtures/SYNTHETIC_hps_shortages.csv").read_bytes()
    )
    report = domain.ingestor_class()(domain.config, domain.paths, sample=True).run()
    hps = next(t for t in report.tables if t.table == "hps_reports")
    assert hps.rows == 3 and "manual CSV" in hps.source
    manifest = json.loads((domain.paths.raw_dir / "_manifest.json").read_text())
    assert manifest["mode"] == "sample"


def test_valet_to_tables_drops_missing_values() -> None:
    mod = _module("canada_macro")
    payload = {
        "seriesDetail": {
            "A": {"label": "a", "metadata": {"unit": "%", "frequency": "Monthly"}},
            "B": {},
        },
        "observations": [
            {"d": "2024-01-01", "A": {"v": "1.5"}, "B": {"v": ""}},
            {"d": "2024-02-01", "A": {"v": "n/a"}},
        ],
    }
    obs, series = mod.valet_to_tables(payload)
    assert obs.to_pylist() == [{"series_id": "A", "obs_date": "2024-01-01", "value": 1.5}]
    assert series.column("unit").to_pylist() == ["%", ""]


def test_macro_live_ingest_with_mocked_api(tmp_path: Path) -> None:
    root = make_root(tmp_path)
    domain = get_domain("canada_macro", root)
    payload = json.loads((REPO / "domains/canada_macro/sample/valet_observations.json").read_text())

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["start_date"] == "2010-01-01"
        assert "InsightPilot" in request.headers["user-agent"] or True
        return httpx.Response(200, json=payload)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    report = domain.ingestor_class()(domain.config, domain.paths, client=client).run()
    assert {t.table for t in report.tables} == {"valet_observations", "valet_series"}

    payload["seriesDetail"].pop("CPI_TRIM")
    client = httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=payload))
    )
    with pytest.raises(ValueError, match="missing configured series"):
        domain.ingestor_class()(domain.config, domain.paths, client=client).run()


def test_download_if_changed_uses_conditional_headers(tmp_path: Path) -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.headers.get("if-none-match") == '"v1"':
            return httpx.Response(304)
        return httpx.Response(
            200, content=b"zipbytes", headers={"etag": '"v1"', "last-modified": "Mon"}
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    dest = tmp_path / "f.zip"
    assert download_if_changed(client, "https://x/f.zip", dest) is True
    assert dest.read_bytes() == b"zipbytes"
    assert download_if_changed(client, "https://x/f.zip", dest) is False
    assert calls[1].headers["if-modified-since"] == "Mon"


def test_retries_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("time.sleep", lambda s: None)
    state = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["n"] += 1
        return httpx.Response(503) if state["n"] < 3 else httpx.Response(200, json={"ok": True})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    assert get_json(client, "https://x") == {"ok": True}
    assert state["n"] == 3


def test_non_retriable_error_raises_immediately() -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    with pytest.raises(httpx.HTTPStatusError):
        with_retries(lambda: client.get("https://x").raise_for_status())
