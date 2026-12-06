"""Overview: headline KPIs and the domain's configured charts."""

from __future__ import annotations

import streamlit as st

from common import cached_kpis, current_domain, friendly_errors, kpi_row, page_header, service
from insightpilot.core.registry import get_domain
from insightpilot.ui.figures import chart_figure

domain = current_domain()
cfg = get_domain(domain).config
page_header(cfg.title, " ".join(cfg.description.split()))

with friendly_errors("KPIs"), st.spinner("Computing KPIs…"):
    kpi_row(cached_kpis(domain))

with friendly_errors("charts"):
    charts = service(domain).charts("overview")
    for i in range(0, len(charts), 2):
        cols = st.columns(2)
        for col, (spec, frame) in zip(cols, charts[i : i + 2], strict=False):
            with col:
                st.plotly_chart(chart_figure(spec, frame), use_container_width=True)
                if spec.help:
                    st.caption(spec.help)
                with st.expander("Table view"):
                    st.dataframe(frame, hide_index=True, use_container_width=True)

if cfg.disclaimer:
    st.info(" ".join(cfg.disclaimer.split()), icon="ℹ️")
