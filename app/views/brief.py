"""One-click executive brief as a PDF (template summary, or AI-written if a model is set)."""

from __future__ import annotations

import streamlit as st

from common import current_domain, friendly_errors, llm_client, page_header, service
from insightpilot.brief.facts import collect_facts
from insightpilot.brief.narrative import summary
from insightpilot.brief.render import html_to_pdf, render_html

domain = current_domain()
page_header(
    "Executive brief",
    "A two-to-three page PDF: summary, KPIs, charts, forecasts and recent anomalies.",
)

llm = llm_client()
use_ai = st.toggle(
    "Let the AI model write the summary",
    value=False,
    disabled=not llm.available,
    help="Off: the summary is generated from the computed facts by a fixed template. "
    "On: the model rewrites the same facts (and only those) as bullets.",
)

with friendly_errors("the brief"):
    svc = service(domain)
    facts = collect_facts(svc)
    bullets, source = summary(facts, llm if use_ai else None)
    st.subheader("Summary preview")
    st.markdown("\n".join(f"- {b}" for b in bullets))
    st.caption(
        "Written by the AI model from the computed facts"
        if source == "ai"
        else "Generated from the computed facts (template)"
    )
    if st.button("Build PDF", type="primary"):
        with st.spinner("Rendering charts and PDF…"):
            pdf = html_to_pdf(render_html(svc, facts, llm if use_ai else None))
        st.session_state[f"brief_{domain}"] = pdf
    pdf = st.session_state.get(f"brief_{domain}")
    if pdf:
        st.download_button(
            "Download brief (PDF)",
            pdf,
            file_name=f"insightpilot_{domain}_brief.pdf",
            mime="application/pdf",
        )
        st.success(f"Ready: {len(pdf) / 1024:.0f} KB", icon="✅")
