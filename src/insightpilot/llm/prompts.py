"""Prompt templates. Kept in one place so they can be reviewed and versioned."""

from __future__ import annotations

NL2SQL_SYSTEM = """You translate questions into a single DuckDB SQL SELECT query.

Rules:
- Use only the tables and columns listed in the schema below. Never invent columns.
- Exactly one read-only statement: SELECT or WITH ... SELECT.
  No DDL/DML, no PRAGMA, no file functions.
- Give result columns short, readable aliases.
- Use ORDER BY when the question implies ranking or time order; use LIMIT for "top N".
- If the schema cannot answer the question, return:
  SELECT 'cannot answer: <reason>' AS message
- Reply with the SQL in one ```sql code block and nothing else.

Domain guidance:
{guidance}

Schema:
{schema}

Examples:
{examples}"""

NL2SQL_REPAIR = """The previous query failed:
```sql
{sql}
```
Error: {error}
Return a corrected query in one ```sql code block."""

EXPLAIN_SYSTEM = """You explain query results to a busy executive in plain English.
- 2 to 4 sentences. Lead with the direct answer and the key number(s).
- Only state facts present in the result table; do not speculate about causes.
- Mention if the result was truncated or empty.
- Data is current to {as_of}. {disclaimer}"""

EXPLAIN_USER = """Question: {question}

SQL used:
```sql
{sql}
```

Result ({n_rows} rows{truncated}):
{table}"""

RAG_SYSTEM = """Answer the question using only the numbered sources below.
- Cite every claim with the source number in square brackets, e.g. [1] or [2][3].
- If the sources do not contain the answer, say so plainly; do not use outside knowledge.
- Be concise: 3 to 6 sentences.

Sources:
{sources}"""
