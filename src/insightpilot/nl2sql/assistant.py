"""The 'Ask the Data' flow: question -> SQL -> rows -> plain-English answer (+ chart)."""

from __future__ import annotations

from dataclasses import dataclass

import duckdb
import pandas as pd

from insightpilot.core.config import DomainConfig
from insightpilot.llm.client import LLMClient, LLMError
from insightpilot.llm.prompts import EXPLAIN_SYSTEM, EXPLAIN_USER
from insightpilot.nl2sql.charts import ChartChoice, choose_chart
from insightpilot.nl2sql.generator import GeneratedQuery, generate_and_run
from insightpilot.nl2sql.schema import build_schema_context

EXPLAIN_ROWS = 40


@dataclass
class Answer:
    """Everything the UI shows for one question."""

    query: GeneratedQuery
    explanation: str | None
    chart: ChartChoice | None

    @property
    def frame(self) -> pd.DataFrame | None:
        return self.query.result.frame if self.query.result is not None else None


def frame_to_text(frame: pd.DataFrame, max_rows: int = EXPLAIN_ROWS) -> str:
    """Compact plain-text table for the explanation prompt."""
    if frame.empty:
        return "(no rows)"
    return frame.head(max_rows).to_string(index=False, max_colwidth=60)


class DataAssistant:
    """Stateless per question; holds the connection, schema context and LLM client."""

    def __init__(
        self, config: DomainConfig, con: duckdb.DuckDBPyConnection, llm: LLMClient
    ) -> None:
        self.config = config
        self.con = con
        self.llm = llm
        self.schema = build_schema_context(con, config.nl2sql.tables)
        as_of = (
            con.execute(config.data_as_of_sql).fetchall()[0][0] if config.data_as_of_sql else None
        )
        self.as_of = str(as_of) if as_of is not None else "unknown"

    def ask(self, question: str, explain: bool = True) -> Answer:
        """Answer ``question``. Raises :class:`LLMError` only if no model is reachable."""
        query = generate_and_run(
            question, llm=self.llm, con=self.con, schema=self.schema, spec=self.config.nl2sql
        )
        if query.result is None:
            return Answer(query, None, None)
        frame = query.result.frame
        explanation = self._explain(query) if explain else None
        return Answer(query, explanation, choose_chart(frame))

    def _explain(self, query: GeneratedQuery) -> str | None:
        assert query.result is not None and query.validated is not None
        result = query.result
        messages = [
            {
                "role": "system",
                "content": EXPLAIN_SYSTEM.format(
                    as_of=self.as_of, disclaimer=" ".join(self.config.disclaimer.split())
                ),
            },
            {
                "role": "user",
                "content": EXPLAIN_USER.format(
                    question=query.question,
                    sql=query.validated.sql,
                    n_rows=len(result.frame),
                    truncated=", truncated" if result.truncated else "",
                    table=frame_to_text(result.frame),
                ),
            },
        ]
        try:
            return self.llm.complete(messages, max_tokens=400).text
        except LLMError:
            return None  # the table and chart are still useful without prose
