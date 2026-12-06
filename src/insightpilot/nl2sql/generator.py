"""Turn a question into validated SQL with the LLM, with one self-repair attempt."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import duckdb

from insightpilot.core.config import Nl2SqlSpec
from insightpilot.llm.client import LLMClient, LLMError, Messages
from insightpilot.llm.prompts import NL2SQL_REPAIR, NL2SQL_SYSTEM
from insightpilot.nl2sql.executor import QueryExecutionError, QueryResult, execute
from insightpilot.nl2sql.validator import UnsafeSQLError, ValidatedSQL, validate_sql

_SQL_BLOCK = re.compile(r"```(?:sql|duckdb)?\s*\n?(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_sql(text: str) -> str:
    """Pull the SQL out of a model reply (fenced block preferred, else the raw text)."""
    match = _SQL_BLOCK.search(text)
    return (match.group(1) if match else text).strip().rstrip(";").strip()


def format_examples(spec: Nl2SqlSpec) -> str:
    """Render the few-shot examples from the domain config."""
    return (
        "\n\n".join(
            f"Q: {ex['question']}\n```sql\n{ex['sql'].strip()}\n```" for ex in spec.examples
        )
        or "(none)"
    )


def build_messages(question: str, schema: str, spec: Nl2SqlSpec) -> Messages:
    """System prompt with schema + guidance + examples, then the user question."""
    system = NL2SQL_SYSTEM.format(
        guidance=spec.guidance.strip() or "(none)", schema=schema, examples=format_examples(spec)
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": question}]


@dataclass
class SQLAttempt:
    """One model attempt and what happened to it."""

    sql: str
    error: str | None = None


@dataclass
class GeneratedQuery:
    """Final outcome of generation: the validated query and its result, or an error."""

    question: str
    attempts: list[SQLAttempt] = field(default_factory=list)
    validated: ValidatedSQL | None = None
    result: QueryResult | None = None
    error: str | None = None
    provider: str | None = None

    @property
    def sql(self) -> str | None:
        """The last SQL the model produced (shown to the user even when it failed)."""
        return self.attempts[-1].sql if self.attempts else None

    @property
    def ok(self) -> bool:
        return self.result is not None


def generate_and_run(
    question: str,
    *,
    llm: LLMClient,
    con: duckdb.DuckDBPyConnection,
    schema: str,
    spec: Nl2SqlSpec,
    max_repairs: int = 1,
) -> GeneratedQuery:
    """Ask for SQL, validate, execute; on a validation or execution error, ask once to repair.
    An LLM error on the first call (no key, all providers down) propagates to the caller;
    on a repair call it ends generation with the first attempt's error."""
    out = GeneratedQuery(question)
    messages = build_messages(question, schema, spec)
    for attempt_no in range(max_repairs + 1):
        try:
            response = llm.complete(messages)
        except LLMError:
            if attempt_no == 0:
                raise
            return out  # repair unavailable: keep the first attempt's error
        out.provider = response.provider
        sql = extract_sql(response.text)
        attempt = SQLAttempt(sql)
        out.attempts.append(attempt)
        try:
            validated = validate_sql(sql, spec.tables, spec.row_limit)
            out.result = execute(con, validated, spec.timeout_s)
            out.validated = validated
            out.error = None
            return out
        except (UnsafeSQLError, QueryExecutionError) as exc:
            attempt.error = out.error = str(exc)
        except TimeoutError as exc:  # do not retry slow queries
            attempt.error = out.error = str(exc)
            return out
        if attempt_no < max_repairs:
            messages = [
                *messages,
                {"role": "assistant", "content": response.text},
                {"role": "user", "content": NL2SQL_REPAIR.format(sql=sql, error=attempt.error)},
            ]
    return out
