"""Explore: slice a measure by any dimension over a chosen date range."""

from __future__ import annotations

import streamlit as st

from common import current_domain, download_csv, friendly_errors, page_header, service
from insightpilot.core.registry import get_domain
from insightpilot.ui.figures import chart_figure, explore_figure

domain = current_domain()
cfg = get_domain(domain).config
page_header("Explore", "Break a measure down by any dimension. Smaller groups fold into 'Other'.")

ex = cfg.explore
if ex is None:
    st.info("This domain has no drill-down configured.")
    st.stop()

nice = lambda s: s.replace("n_", "").replace("_", " ").capitalize()  # noqa: E731

with friendly_errors("the explorer"):
    svc = service(domain)
    lo, hi = svc.date_bounds()
    c1, c2, c3, c4 = st.columns([1, 1, 1.4, 0.8])
    measure = c1.selectbox(
        "Measure", ex.measures, index=ex.measures.index(ex.default_measure), format_func=nice
    )
    dimension = c2.selectbox(
        "Split by", ex.dimensions, index=ex.dimensions.index(ex.default_dimension), format_func=nice
    )
    start, end = c3.slider(
        "Date range",
        min_value=lo,
        max_value=hi,
        value=(max(lo, hi.replace(year=hi.year - 5)), hi),
        format="MMM YYYY",
    )
    grain = c4.selectbox("Grain", ex.grains, index=0)
    filters = {}
    with st.expander("Filters"):
        fcols = st.columns(3)
        for i, dim in enumerate(d for d in ex.dimensions if d != dimension):
            chosen = fcols[i % 3].multiselect(nice(dim), svc.dimension_values(dim))
            if chosen:
                filters[dim] = chosen
    frame = svc.explore(measure, dimension, start, end, grain, filters)
    title = f"{nice(measure)} by {nice(dimension)} per {grain}"
    st.plotly_chart(explore_figure(frame, dimension, measure, title), use_container_width=True)
    if ex.note:
        st.caption(ex.note)
    totals = (
        frame.groupby(dimension, as_index=False)[measure]
        .sum()
        .sort_values(measure, ascending=False)
    )
    totals["share_%"] = (100 * totals[measure] / totals[measure].sum()).round(1)
    left, right = st.columns([1, 1])
    with left:
        st.subheader("Totals for the period")
        st.dataframe(totals, hide_index=True, use_container_width=True)
    with right:
        st.subheader("Data")
        st.dataframe(frame, hide_index=True, use_container_width=True, height=300)
        download_csv(frame, f"{domain}_{measure}_by_{dimension}")

with friendly_errors("extra charts"):
    for spec, data in service(domain).charts("explore"):
        st.plotly_chart(chart_figure(spec, data), use_container_width=True)
