"""Read-only data access for one domain: KPIs, charts, drill-downs, forecasts, anomalies.

Everything the app and the brief display comes through here, so it is tested once."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import duckdb
import pandas as pd

from insightpilot.core.appdb import materialise_app_db, open_app_db
from insightpilot.core.config import ChartSpec, KpiSpec
from insightpilot.core.logging import get_logger
from insightpilot.core.registry import Domain
from insightpilot.ui.format import delta_color, format_delta, format_value

log = get_logger(__name__)


@dataclass(frozen=True)
class KpiValue:
    """A computed KPI ready to render."""

    spec: KpiSpec
    value: str
    delta: str | None
    delta_color: str
    as_of: str | None
    raw: Any


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


class DomainService:
    """Wraps the read-only app database of one domain."""

    def __init__(self, domain: Domain, con: duckdb.DuckDBPyConnection | None = None) -> None:
        self.domain = domain
        self.config = domain.config
        if con is None:
            materialise_app_db(domain.paths)
            con = open_app_db(domain.paths)
        self.con = con

    def query(self, sql: str, params: list[Any] | None = None) -> pd.DataFrame:
        """Run trusted (config-defined) SQL on a fresh cursor."""
        cur = self.con.cursor()
        try:
            return cur.execute(sql, params or []).df()
        finally:
            cur.close()

    # ---- metadata -----------------------------------------------------------------------
    def meta(self) -> dict[str, Any]:
        """Build metadata (_meta) plus data-as-of."""
        row = {str(k): v for k, v in self.query("select * from _meta").iloc[0].items()}
        if self.config.data_as_of_sql:
            row["data_as_of"] = self.query(self.config.data_as_of_sql).iloc[0, 0]
        return row

    # ---- KPIs ---------------------------------------------------------------------------
    def kpi(self, spec: KpiSpec) -> KpiValue | None:
        """Compute one KPI; ``None`` when it is optional and has no data."""
        try:
            frame = self.query(spec.sql)
        except duckdb.Error as exc:
            log.warning("kpi failed", extra={"kpi": spec.id, "error": str(exc)[:200]})
            if spec.optional:
                return None
            return KpiValue(spec, "n/a", None, "off", None, None)
        if frame.empty or frame["value"].isna().all():
            return None if spec.optional else KpiValue(spec, "—", None, "off", None, None)
        row = frame.iloc[0]
        delta = row["delta"] if "delta" in frame.columns else None
        as_of = str(row["as_of"]) if "as_of" in frame.columns and pd.notna(row["as_of"]) else None
        return KpiValue(
            spec,
            format_value(row["value"], spec.format),
            format_delta(delta, spec.delta_format),
            delta_color(spec.higher_is_better),
            as_of,
            row["value"],
        )

    def kpis(self, ids: list[str] | None = None) -> list[KpiValue]:
        """All KPIs (or the listed ones), skipping optional ones without data."""
        specs = [self.config.kpi(i) for i in ids] if ids else self.config.kpis
        return [k for s in specs if (k := self.kpi(s)) is not None]

    # ---- charts -------------------------------------------------------------------------
    def charts(self, page: str = "overview") -> list[tuple[ChartSpec, pd.DataFrame]]:
        """Charts for a page with their data; optional charts without data are skipped."""
        out = []
        for spec in self.config.charts:
            if spec.page != page:
                continue
            frame = self.chart_frame(spec)
            if frame.empty and spec.optional:
                continue
            out.append((spec, frame))
        return out

    def chart_frame(self, spec: ChartSpec) -> pd.DataFrame:
        """Data for one chart."""
        return self.query(spec.sql)

    # ---- explore ------------------------------------------------------------------------
    def date_bounds(self) -> tuple[date, date]:
        """First and last date of the explore table."""
        ex = self.config.explore
        assert ex is not None
        lo, hi = self.query(
            f"select min({_q(ex.date_column)}), max({_q(ex.date_column)}) from {_q(ex.table)}"
        ).iloc[0]
        return pd.Timestamp(lo).date(), pd.Timestamp(hi).date()

    def dimension_values(self, dimension: str) -> list[str]:
        """Distinct values of a dimension, most frequent first."""
        ex = self.config.explore
        assert ex is not None and dimension in ex.dimensions
        frame = self.query(
            f"select {_q(dimension)} as v from {_q(ex.table)} group by 1 "
            f"order by sum({_q(ex.default_measure)}) desc nulls last, 1"
        )
        return [str(v) for v in frame["v"].dropna()]

    def explore(
        self,
        measure: str,
        dimension: str,
        start: date,
        end: date,
        grain: str = "month",
        filters: dict[str, list[str]] | None = None,
        top_n: int | None = None,
    ) -> pd.DataFrame:
        """Measure over time split by ``dimension`` (top N kept, the rest folded to
        'Other'). Identifiers are checked against the config; values are bound."""
        ex = self.config.explore
        assert ex is not None
        if measure not in ex.measures or dimension not in ex.dimensions:
            raise ValueError("measure/dimension not configured for this domain")
        if grain not in ("month", "quarter", "year", "week", "day"):
            raise ValueError(f"unsupported grain {grain}")
        top_n = top_n or ex.top_n
        where = [f"{_q(ex.date_column)} between ? and ?"]
        params: list[Any] = [start, end]
        for col, values in (filters or {}).items():
            if col not in ex.dimensions:
                raise ValueError(f"unknown filter column {col}")
            if values:
                where.append(f"{_q(col)} in ({', '.join('?' for _ in values)})")
                params.extend(values)
        cond = " and ".join(where)
        d, m = _q(dimension), _q(measure)
        sql = f"""
            with base as (
                select date_trunc('{grain}', {_q(ex.date_column)}) as period,
                       coalesce(cast({d} as varchar), 'Not recorded') as dim, {m} as val
                from {_q(ex.table)} where {cond}
            ),
            ranked as (
                select dim, row_number() over (order by sum(val) desc, dim) as rnk
                from base group by dim
            )
            select cast(period as date) as period,
                   case when rnk <= {int(top_n)} then b.dim else 'Other' end as {d},
                   sum(val) as {m}
            from base b join ranked r using (dim)
            group by 1, 2 order by 1, 2
        """
        frame = self.query(sql, params)
        frame["period"] = pd.to_datetime(frame["period"]).dt.date
        return frame

    # ---- forecasts ----------------------------------------------------------------------
    def forecast_runs(self) -> pd.DataFrame:
        """One row per forecast target with its selected model."""
        runs = self.query("select * from ml_forecast_runs")
        order = {t.id: i for i, t in enumerate(self.config.forecasting)}
        runs["_o"] = runs["target_id"].map(order).fillna(len(order))
        return runs.sort_values(["_o", "target_id"]).drop(columns="_o").reset_index(drop=True)

    def forecast_bundle(self, target_id: str) -> dict[str, pd.DataFrame]:
        """History, forward forecast, backtest predictions and metrics for a target."""
        target = self.config.forecast_target(target_id)
        history = self.query(target.sql)
        history["ds"] = pd.to_datetime(history["ds"])
        return {
            "history": history,
            "forecast": self.query(
                "select * from ml_forecasts where target_id = ? order by ds", [target_id]
            ),
            "backtest": self.query(
                "select * from ml_backtest_predictions where target_id = ? order by cutoff, ds",
                [target_id],
            ),
            "metrics": self.query(
                "select model, mae, rmse, mase, skill_vs_baseline_pct, is_baseline, is_selected "
                "from ml_backtest_metrics where target_id = ? order by mae",
                [target_id],
            ),
        }

    # ---- anomalies ----------------------------------------------------------------------
    def anomalies(self, target_id: str | None = None, recent_only: bool = False) -> pd.DataFrame:
        """Flagged anomalies, strongest first."""
        where, params = ["1 = 1"], []
        if target_id:
            where.append("target_id = ?")
            params.append(target_id)
        if recent_only:
            where.append("is_recent")
        return self.query(
            f"select * from ml_anomalies where {' and '.join(where)} "
            "order by is_recent desc, abs(score) desc",
            params,
        )

    # ---- statistics (SPC, rates) --------------------------------------------------------
    def has_table(self, name: str) -> bool:
        """True if the app database has ``name`` (older artifacts may predate a table)."""
        found = self.query(
            "select count(*) as n from information_schema.tables where table_name = ?", [name]
        )
        return bool(found.iloc[0, 0])

    def spc_series_ids(self, target_id: str) -> list[str]:
        """Series in an SPC chart, in the order the config SQL returned them."""
        if not self.has_table("stat_spc"):
            return []
        ids = self.query(
            "select series_id, min(rowid) as o from stat_spc where target_id = ? "
            "group by series_id order by o",
            [target_id],
        )
        return [str(s) for s in ids["series_id"]]

    def spc_chart(self, target_id: str, series_id: str) -> pd.DataFrame:
        """Every point of one XmR chart, oldest first."""
        frame = self.query(
            "select * from stat_spc where target_id = ? and series_id = ? order by ds",
            [target_id, series_id],
        )
        frame["ds"] = pd.to_datetime(frame["ds"])
        return frame

    def spc_signals(self, target_ids: list[str] | None = None, last_n: int = 4) -> pd.DataFrame:
        """Signals among each chart's last ``last_n`` points (what a brief should mention)."""
        if not self.has_table("stat_spc"):
            return pd.DataFrame()
        ids = target_ids if target_ids is not None else [t.id for t in self.config.spc]
        if not ids:
            return pd.DataFrame()
        marks = ",".join("?" * len(ids))
        return self.query(
            f"""select * from (
                  select *, row_number() over (partition by target_id, series_id
                                               order by ds desc) as recency
                  from stat_spc where target_id in ({marks}))
                where recency <= ? and signal order by ds desc, target_id, series_id""",
            [*ids, last_n],
        )

    def rate_estimates(self, rate_id: str) -> pd.DataFrame:
        """Rates with confidence intervals for one rate target."""
        if not self.has_table("stat_rates"):
            return pd.DataFrame()
        return self.query(
            "select * from stat_rates where target_id = ? order by subset, period, group_name",
            [rate_id],
        )

    def rate_tests(self, rate_id: str) -> pd.DataFrame:
        """Rate-ratio tests for one rate target."""
        if not self.has_table("stat_rate_tests"):
            return pd.DataFrame()
        return self.query(
            "select * from stat_rate_tests where target_id = ? "
            "order by comparison, subset, period, group_name",
            [rate_id],
        )
