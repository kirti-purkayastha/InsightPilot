from pathlib import Path

import pytest
import yaml

from insightpilot.core.config import DomainConfig, load_config
from insightpilot.core.paths import domain_paths, project_root
from insightpilot.core.registry import DomainNotFoundError, get_domain, list_domains
from insightpilot.ingest.base import BaseIngestor

REPO = Path(__file__).resolve().parents[1]


def test_both_domain_packs_load_and_validate() -> None:
    assert {"drug_shortages", "canada_macro"} <= set(list_domains(REPO))
    for name in list_domains(REPO):
        domain = get_domain(name, REPO)
        assert isinstance(domain.config, DomainConfig)
        assert issubclass(domain.ingestor_class(), BaseIngestor)
        cfg = domain.config
        # every id referenced by the brief exists
        for kpi in cfg.brief.kpis:
            cfg.kpi(kpi)
        for chart in cfg.brief.charts:
            cfg.chart(chart)
        for target in cfg.brief.forecast_targets:
            cfg.forecast_target(target)
        for target in cfg.brief.anomaly_targets:
            cfg.anomaly_target(target)


def test_lookup_unknown_id_raises() -> None:
    cfg = get_domain("canada_macro", REPO).config
    with pytest.raises(KeyError, match="Unknown KPI"):
        cfg.kpi("nope")


def test_unknown_domain_raises() -> None:
    with pytest.raises(DomainNotFoundError):
        get_domain("not_a_domain", REPO)


def test_invalid_config_is_rejected(tmp_path: Path) -> None:
    raw = yaml.safe_load((REPO / "domains/canada_macro/config.yaml").read_text())
    raw["name"] = "Bad Name"
    bad = tmp_path / "config.yaml"
    bad.write_text(yaml.safe_dump(raw))
    with pytest.raises(ValueError, match="slug"):
        load_config(bad)
    bad.write_text("- just a list")
    with pytest.raises(ValueError, match="mapping"):
        load_config(bad)


def test_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INSIGHTPILOT_HOME", str(tmp_path))
    assert project_root() == tmp_path.resolve()
    p = domain_paths("x").ensure()
    assert p.raw_dir.is_dir() and p.artifacts_dir.is_dir()
    assert p.app_db.name == "app.duckdb"
    monkeypatch.delenv("INSIGHTPILOT_HOME")
    monkeypatch.chdir(REPO)
    assert project_root() == REPO
