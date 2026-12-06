"""Typed domain-pack configuration loaded from ``domains/<name>/config.yaml``.

Every domain-specific value (sources, KPIs, charts, forecast targets, NL2SQL allowlist, ...)
lives in YAML and is validated here, so the core code never hard-codes a domain.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal, TypeVar

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

_T = TypeVar("_T", bound=BaseModel)

ValueFormat = Literal["int", "float", "pct", "pp", "bp", "rate", "fx", "text"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceSpec(_Model):
    """Provenance metadata for an upstream source (shown in the app and the brief)."""

    id: str
    name: str
    url: str
    licence: str
    refresh: str
    automated: bool = True
    notes: str = ""


class KpiSpec(_Model):
    """A headline number. ``sql`` must return one row with a ``value`` column and,
    optionally, ``delta`` (same unit as ``delta_format``) and ``as_of``."""

    id: str
    label: str
    sql: str
    format: ValueFormat = "int"
    delta_format: ValueFormat | None = None
    delta_label: str = ""
    higher_is_better: bool | None = None
    help: str = ""
    optional: bool = False


class ChartSpec(_Model):
    """A chart on the Overview/Explore pages. ``sql`` returns a tidy frame."""

    id: str
    title: str
    sql: str
    kind: Literal["line", "bar", "barh", "area"] = "line"
    x: str
    y: str
    color: str | None = None
    page: Literal["overview", "explore"] = "overview"
    help: str = ""
    optional: bool = False


class ExploreSpec(_Model):
    """Drill-down page: a time series broken down by a chosen dimension."""

    table: str
    date_column: str
    measures: list[str]
    dimensions: list[str]
    default_measure: str
    default_dimension: str
    top_n: int = 10
    grains: list[Literal["month", "quarter", "year"]] = ["month", "quarter", "year"]
    note: str = ""


class ForecastTarget(_Model):
    """A series to backtest and forecast. ``sql`` returns columns ``ds`` (date) and ``y``."""

    id: str
    label: str
    sql: str
    freq: Literal["MS", "QS", "D", "W"] = "MS"
    season_length: int = 12
    horizon: int = 6
    n_windows: int = 6
    step_size: int = 1
    unit: str = ""
    models: list[Literal["AutoETS", "AutoARIMA", "AutoTheta", "Naive"]] = ["AutoETS", "AutoARIMA"]


class AnomalyTarget(_Model):
    """Series to scan for anomalies. ``sql`` returns ``series_id``, ``ds`` and ``y``."""

    id: str
    label: str
    sql: str
    period: int = 12
    method: Literal["stl", "robust_z"] = "stl"
    threshold: float = 3.5
    min_points: int = 24
    lookback: int = 24
    unit: str = ""


class SpcTarget(_Model):
    """A statistical process control (XmR) chart. ``sql`` returns ``series_id``, ``ds``, ``y``.

    Control limits come from the baseline window: points from ``baseline_start`` (or the first
    point), using at most ``baseline_points`` of them. Points before ``baseline_start`` are shown
    for context but not tested for signals."""

    id: str
    label: str
    sql: str
    unit: str = ""
    baseline_start: str | None = None
    baseline_points: int = 20
    higher_is_better: bool | None = None
    non_negative: bool = True
    help: str = ""


class RateTarget(_Model):
    """Population rates with exact Poisson confidence intervals and rate-ratio tests.

    ``sql`` returns ``period``, ``group_name``, ``events`` and ``population`` (and optionally
    ``subset``, e.g. a procedure group). Each group is compared with the rest of
    ``reference_group`` (which must contain it) and with its own previous period."""

    id: str
    label: str
    sql: str
    per: int = 100_000
    unit: str = "per 100,000"
    reference_group: str
    rest_label: str = "the rest"
    period_label: str = "Period"
    group_label: str = "Group"
    confidence: float = 0.95
    caveat: str = ""


class Nl2SqlSpec(_Model):
    """Text-to-SQL guard rails and prompt context."""

    tables: list[str]
    row_limit: int = 500
    timeout_s: float = 10.0
    guidance: str = ""
    examples: list[dict[str, str]] = Field(default_factory=list)


class DocSource(_Model):
    """A public page fetched into the retrieval corpus."""

    url: str
    title: str
    publisher: str
    start_marker: str | None = None
    end_marker: str | None = None


class RagSpec(_Model):
    """Retrieval settings for the domain document corpus."""

    chunk_chars: int = 1200
    chunk_overlap: int = 200
    top_k: int = 4
    sources: list[DocSource] = Field(default_factory=list)


class BriefSpec(_Model):
    """Executive brief layout."""

    title: str
    kpis: list[str]
    charts: list[str] = Field(default_factory=list)
    forecast_targets: list[str] = Field(default_factory=list)
    anomaly_targets: list[str] = Field(default_factory=list)
    max_anomalies: int = 8
    spc_targets: list[str] = Field(default_factory=list)
    forecast_note: str = ""


class DomainConfig(_Model):
    """Root of a domain pack's ``config.yaml``."""

    name: str
    title: str
    tagline: str
    description: str
    disclaimer: str = ""
    attribution: str
    data_as_of_sql: str
    sources: list[SourceSpec]
    ingest: dict[str, Any] = Field(default_factory=dict)
    dbt_selector: str
    export_tables: list[str] | None = None
    kpis: list[KpiSpec]
    charts: list[ChartSpec] = Field(default_factory=list)
    explore: ExploreSpec | None = None
    forecasting: list[ForecastTarget] = Field(default_factory=list)
    anomalies: list[AnomalyTarget] = Field(default_factory=list)
    spc: list[SpcTarget] = Field(default_factory=list)
    rates: list[RateTarget] = Field(default_factory=list)
    nl2sql: Nl2SqlSpec
    rag: RagSpec = RagSpec()
    brief: BriefSpec
    suggested_questions: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def _slug(cls, v: str) -> str:
        if not v.replace("_", "").isalnum() or not v.islower():
            raise ValueError("domain name must be a lower-case slug (letters, digits, _)")
        return v

    def kpi(self, kpi_id: str) -> KpiSpec:
        """Look up a KPI by id."""
        return _by_id(self.kpis, kpi_id, "KPI")

    def chart(self, chart_id: str) -> ChartSpec:
        """Look up a chart by id."""
        return _by_id(self.charts, chart_id, "chart")

    def forecast_target(self, target_id: str) -> ForecastTarget:
        """Look up a forecast target by id."""
        return _by_id(self.forecasting, target_id, "forecast target")

    def anomaly_target(self, target_id: str) -> AnomalyTarget:
        """Look up an anomaly target by id."""
        return _by_id(self.anomalies, target_id, "anomaly target")

    def spc_target(self, target_id: str) -> SpcTarget:
        """Look up an SPC chart by id."""
        return _by_id(self.spc, target_id, "SPC chart")

    def rate_target(self, target_id: str) -> RateTarget:
        """Look up a rate target by id."""
        return _by_id(self.rates, target_id, "rate")


def _by_id(items: list[_T], item_id: str, kind: str) -> _T:
    for item in items:
        if getattr(item, "id", None) == item_id:
            return item
    raise KeyError(f"Unknown {kind} '{item_id}'")


def load_config(path: Path) -> DomainConfig:
    """Parse and validate a domain ``config.yaml``."""
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    if not isinstance(raw, dict):
        raise ValueError(f"{path} must contain a YAML mapping")
    return DomainConfig.model_validate(raw)
