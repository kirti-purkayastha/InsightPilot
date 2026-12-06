import json
from pathlib import Path

import duckdb
import pytest

from insightpilot.core.registry import get_domain
from insightpilot.pipeline.transform import TransformError, run_transform
from tests.conftest import make_root


def test_sample_marts_are_built(built_root: Path) -> None:
    ds = get_domain("drug_shortages", built_root)
    with duckdb.connect(str(ds.paths.warehouse), read_only=True) as con:
        n, first, last = con.execute(
            "select count(*), min(received_date), max(received_date) from marts.fct_adverse_reports"
        ).fetchone()  # type: ignore[misc]
        assert n > 5000
        assert str(first) >= "2010-01-01" and str(last) <= "2024-11-30"
        assert con.execute("select count(*) from marts.fct_shortage_reports").fetchone() == (0,)
    macro = get_domain("canada_macro", built_root)
    with duckdb.connect(str(macro.paths.warehouse), read_only=True) as con:
        assert con.execute("select count(*) from marts.fct_rates_daily").fetchone()[0] > 2000  # type: ignore[index]
    assert (built_root / "dbt/target/canada_macro/catalog.json").exists()


def test_two_digit_year_guard_ran_and_passed(built_root: Path) -> None:
    # run_results.json is from the last dbt command (docs generate), so read the build log
    # through the manifest + the warehouse instead: the singular test must exist and the
    # data it guards must satisfy it.
    manifest = json.loads((built_root / "dbt/target/drug_shortages/manifest.json").read_text())
    assert any("assert_cv_no_future_reports" in k for k in manifest["nodes"])
    ds = get_domain("drug_shortages", built_root)
    with duckdb.connect(str(ds.paths.warehouse), read_only=True) as con:
        future = con.execute(
            """select count(*) from marts.fct_adverse_reports f, marts.dim_cv_extract e
               where f.received_date > e.extract_date"""
        ).fetchone()
    assert future == (0,)


def test_transform_without_ingest_fails(tmp_path: Path) -> None:
    domain = get_domain("canada_macro", make_root(tmp_path))
    with pytest.raises(TransformError, match="ingest"):
        run_transform(domain)
