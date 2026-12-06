import json
from pathlib import Path

import pytest

from insightpilot.core.appdb import ArtifactsMissingError, materialise_app_db, open_app_db
from insightpilot.core.registry import get_domain
from insightpilot.pipeline.export import ML_TABLE_DOCS
from tests.conftest import make_root


@pytest.mark.parametrize("name", ["drug_shortages", "canada_macro"])
def test_app_db_has_marts_ml_tables_and_docs(trained_root: Path, name: str) -> None:
    domain = get_domain(name, trained_root)
    manifest = json.loads(domain.paths.app_manifest.read_text())
    assert manifest["mode"] == "sample"
    con = open_app_db(domain.paths)
    tables = {r[0] for r in con.execute("show tables").fetchall()}
    assert set(ML_TABLE_DOCS) <= tables
    assert set(domain.config.nl2sql.tables) <= tables
    if domain.config.export_tables:
        assert "fct_adverse_reports" not in tables
    runs = con.execute("select count(*) from ml_forecast_runs").fetchall()[0][0]
    assert runs == len(domain.config.forecasting)
    undocumented = con.execute(
        "select table_name, column_name from _schema_docs where column_description = '' "
        "and table_name in (select unnest(?::varchar[]))",
        [domain.config.nl2sql.tables],
    ).fetchall()
    assert undocumented == [], f"columns without dbt docs: {undocumented}"
    for kpi in domain.config.kpis:
        rows = con.execute(kpi.sql).fetchall()
        assert kpi.optional or rows, kpi.id
    for chart in domain.config.charts:
        con.execute(chart.sql).fetchall()
    with pytest.raises(Exception, match=r"read-only|Permission|lock"):
        con.execute("create table x (a int)")
    con.close()
    # second call reuses the materialised file
    assert materialise_app_db(domain.paths) == materialise_app_db(domain.paths)


def test_missing_artifacts_message(tmp_path: Path) -> None:
    domain = get_domain("canada_macro", make_root(tmp_path))
    with pytest.raises(ArtifactsMissingError, match="run-all"):
        open_app_db(domain.paths)
