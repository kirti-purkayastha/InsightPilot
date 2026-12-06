"""Ask the data (NL->SQL, read-only) and ask the documents (RAG with citations)."""

from __future__ import annotations

import streamlit as st

from common import current_domain, friendly_errors, llm_client, page_header, service
from insightpilot.core.config import ChartSpec
from insightpilot.core.registry import get_domain
from insightpilot.llm.client import LLMError
from insightpilot.nl2sql.assistant import DataAssistant
from insightpilot.rag.answer import answer_question
from insightpilot.rag.index import IndexMissingError, Retriever
from insightpilot.ui.figures import chart_figure, style

domain = current_domain()
dom = get_domain(domain)
cfg = dom.config
page_header(
    "Ask the data", "Plain-English questions answered with read-only SQL or the source documents."
)

llm = llm_client()
NO_KEY = (
    "**No AI model is configured**, so questions about the data are switched off. "
    "Everything else works. To turn this on, add a free key in the sidebar "
    "(*AI model*), or set `GEMINI_API_KEY`, `GROQ_API_KEY` or `OPENROUTER_API_KEY` in `.env`, "
    "or point `OLLAMA_API_BASE` at a local Ollama."
)


@st.cache_resource(show_spinner="Loading the document index…")
def retriever(domain: str) -> Retriever:
    return Retriever(get_domain(domain).paths.rag_dir)


def render_answer(answer: object) -> None:
    from insightpilot.nl2sql.assistant import Answer

    assert isinstance(answer, Answer)
    q = answer.query
    if q.sql:
        st.code(q.sql, language="sql")
    if len(q.attempts) > 1:
        st.caption(f"First attempt failed ({q.attempts[0].error}); the model repaired it.")
    if q.error and answer.frame is None:
        st.error(f"The query was not run: {q.error}", icon="🛑")
        return
    if answer.explanation:
        st.markdown(answer.explanation)
    frame = answer.frame
    assert frame is not None and q.result is not None
    if answer.chart is not None:
        c = answer.chart
        if c.kind == "bar":  # categories read best as horizontal bars
            spec = ChartSpec(id="answer", title="", sql="-", kind="barh", x=c.y, y=c.x)
        else:
            spec = ChartSpec(
                id="answer", title="", sql="-", kind="line", x=c.x, y=c.y, color=c.color
            )
        st.plotly_chart(style(chart_figure(spec, frame), height=340), use_container_width=True)
    st.dataframe(frame, hide_index=True, use_container_width=True)
    note = " (truncated to the row limit)" if q.result.truncated else ""
    st.caption(
        f"{len(frame)} rows{note} · {q.result.elapsed_s * 1000:.0f} ms · model: {q.provider}"
    )


tab_data, tab_docs = st.tabs(["📊 Data", "📚 Documents"])

with tab_data:
    if not llm.available:
        st.info(NO_KEY, icon="🔑")
    else:
        history = st.session_state.setdefault(f"chat_{domain}", [])
        st.caption("Suggestions: " + " · ".join(f"*{s}*" for s in cfg.suggested_questions[:3]))
        for item in history:
            with st.chat_message("user"):
                st.markdown(item["question"])
            with st.chat_message("assistant"):
                render_answer(item["answer"])
        question = st.chat_input("Ask a question about the data…", key=f"ask_{domain}")
        if question:
            with st.chat_message("user"):
                st.markdown(question)
            with st.chat_message("assistant"), friendly_errors("the answer"):
                try:
                    with st.spinner("Writing and checking SQL…"):
                        assistant = DataAssistant(cfg, service(domain).con, llm)
                        answer = assistant.ask(question)
                    render_answer(answer)
                    history.append({"question": question, "answer": answer})
                except LLMError as exc:
                    st.error(f"The AI model could not be reached: {exc}", icon="📡")
        st.caption(
            f"Safety: read-only database, SELECT-only, {len(cfg.nl2sql.tables)} allow-listed "
            f"tables, max {cfg.nl2sql.row_limit} rows, {cfg.nl2sql.timeout_s:g}s timeout."
        )

with tab_docs:
    st.caption(
        f"{len(cfg.rag.sources)} public source documents for this domain. "
        "Answers cite the passages they use."
    )
    if not llm.available:
        st.caption("No AI model: you get the most relevant passages instead of a written answer.")
    with st.form(f"docs_{domain}"):
        question = st.text_input(
            "Question about the documents",
            placeholder="e.g. How quickly must a shortage be reported?",
        )
        asked = st.form_submit_button("Search")
    if asked and question:
        with friendly_errors("the document answer"):
            try:
                with st.spinner("Searching the documents…"):
                    rag = answer_question(
                        question, retriever(domain), llm if llm.available else None, cfg.rag.top_k
                    )
            except IndexMissingError:
                st.warning(f"No document index yet. Run `insightpilot index {domain}`.")
                st.stop()
            st.markdown(rag.text)
            for c in rag.citations:
                with st.expander(
                    f"[{c.number}] {c.title}" + (f" — {c.heading}" if c.heading else "")
                ):
                    st.markdown(c.excerpt)
                    st.caption(
                        f"{c.publisher} · retrieved {c.retrieved} · [source]({c.source_url})"
                        f" · relevance {c.score:.2f}"
                    )
