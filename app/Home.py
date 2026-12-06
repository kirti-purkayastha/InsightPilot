"""InsightPilot: Streamlit entry point. Run with `streamlit run app/Home.py`."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))  # make `common` importable from views

st.set_page_config(page_title="InsightPilot", page_icon="🧭", layout="wide")

from common import sidebar  # noqa: E402

VIEWS = Path(__file__).parent / "views"
pages = [
    st.Page(VIEWS / "overview.py", title="Overview", icon="📊", default=True),
    st.Page(VIEWS / "explore.py", title="Explore", icon="🔎"),
    st.Page(VIEWS / "forecasts.py", title="Forecasts & anomalies", icon="📈"),
    st.Page(VIEWS / "statistics.py", title="Statistics", icon="🧪"),
    st.Page(VIEWS / "ask.py", title="Ask the data", icon="💬"),
    st.Page(VIEWS / "brief.py", title="Executive brief", icon="📄"),
]
nav = st.navigation(pages)
sidebar()
nav.run()
