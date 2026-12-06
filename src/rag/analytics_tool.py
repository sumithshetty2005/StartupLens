"""Read-only SQL analytics over the normalized startup failure corpus."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from typing import Any

from langchain_groq import ChatGroq

from src.rag.config import settings
from src.rag.groq import invoke_groq_with_rotation
from src.rag.ingestion import load_and_normalize_records


_DB_LOCK = threading.RLock()
_DB_CONNECTION: sqlite3.Connection | None = None
_MAX_RESULT_ROWS = 1000
_MUTATING_KEYWORDS = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|DROP|ALTER|ATTACH|COPY|CREATE|REPLACE|TRUNCATE|PRAGMA|VACUUM|REINDEX|DETACH)\b",
    re.IGNORECASE,
)


def _build_database() -> sqlite3.Connection:
    global _DB_CONNECTION
    if _DB_CONNECTION is not None:
        return _DB_CONNECTION

    with _DB_LOCK:
        if _DB_CONNECTION is not None:
            return _DB_CONNECTION

        connection = sqlite3.connect(":memory:", check_same_thread=False)
        connection.row_factory = sqlite3.Row
        connection.execute(
            """CREATE TABLE startups (
                name TEXT NOT NULL,
                sector TEXT,
                start_year INTEGER,
                end_year INTEGER,
                lifespan_years REAL,
                funding_usd REAL,
                what_they_did TEXT,
                why_they_failed TEXT,
                takeaway TEXT,
                failure_reasons TEXT,
                is_thin_record INTEGER NOT NULL
            )"""
        )

        records = load_and_normalize_records()
        connection.executemany(
            """INSERT INTO startups (
                name, sector, start_year, end_year, lifespan_years, funding_usd,
                what_they_did, why_they_failed, takeaway, failure_reasons, is_thin_record
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    record.name,
                    record.sector,
                    record.start_year,
                    record.end_year,
                    record.lifespan_years,
                    record.funding_usd,
                    record.what_they_did,
                    record.why_they_failed,
                    record.takeaway,
                    json.dumps(record.failure_reasons, ensure_ascii=False),
                    int(record.is_thin_record),
                )
                for record in records
            ],
        )
        connection.execute("CREATE INDEX startups_sector_idx ON startups(sector)")
        connection.execute("CREATE INDEX startups_end_year_idx ON startups(end_year)")
        connection.commit()

        # The query connection stays read-only after its one-time population.
        connection.execute("PRAGMA query_only = ON")
        connection.set_authorizer(_read_only_startups_authorizer)
        _DB_CONNECTION = connection
        return connection


def _read_only_startups_authorizer(
    action: int,
    arg1: str | None,
    arg2: str | None,
    database: str | None,
    trigger: str | None,
) -> int:
    del arg2, database, trigger
    allowed_actions = {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_FUNCTION,
        sqlite3.SQLITE_RECURSIVE,
    }
    if action in allowed_actions:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and arg1 == "startups":
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def _strip_comments(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return re.sub(r"--[^\r\n]*", " ", sql)


def _mask_literals(sql: str) -> str:
    # Ignore keyword-looking text inside SQL string and quoted-identifier literals.
    return re.sub(r"'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|`[^`]*`", "''", sql)


def validate_read_only_sql(sql: str) -> str:
    """Return normalized SQL or reject anything except one read-only SELECT."""
    candidate = sql.strip()
    candidate = re.sub(r"^```(?:sql)?\s*|\s*```$", "", candidate, flags=re.IGNORECASE).strip()
    candidate = _strip_comments(candidate).strip()
    candidate = candidate.rstrip().removesuffix(";").strip()

    if not re.match(r"^(SELECT|WITH)\b", candidate, flags=re.IGNORECASE):
        raise ValueError("Only SELECT or WITH queries are allowed")

    masked = _mask_literals(candidate)
    if ";" in masked:
        raise ValueError("Only one SQL statement is allowed")
    if _MUTATING_KEYWORDS.search(masked):
        raise ValueError("Mutating SQL keywords are not allowed")
    return candidate


def _generate_sql(query: str) -> str:
    prompt = f"""Write one read-only SQLite SELECT query answering the user's analytical question.

Available table: startups
Columns:
- name TEXT
- sector TEXT
- start_year INTEGER
- end_year INTEGER
- lifespan_years REAL
- funding_usd REAL
- what_they_did TEXT
- why_they_failed TEXT
- takeaway TEXT
- failure_reasons TEXT (JSON array encoded as text; use LIKE for category matching)
- is_thin_record INTEGER (0 or 1)

Use only this table and these columns. Return only SQL beginning with SELECT or WITH. Do not use comments,
multiple statements, PRAGMA, or any mutating operation. Include clear aliases for aggregate columns.

User's question: {query}
"""
    response = invoke_groq_with_rotation(
        lambda current_key: ChatGroq(
            model=settings.ROUTER_MODEL_NAME,
            temperature=0.0,
            timeout=30,
            max_retries=0,
            groq_api_key=current_key,
        ),
        prompt,
    )
    content = response.content
    if isinstance(content, list):
        content = "\n".join(str(item.get("text", item)) if isinstance(item, dict) else str(item) for item in content)
    return str(content).strip()


def _summarize(query: str, sql: str, rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No startup records matched this analytical query."
    compact_rows = json.dumps(rows[:30], ensure_ascii=False, default=str)
    if len(compact_rows) > 14_000:
        compact_rows = compact_rows[:14_000] + "…"
    response = invoke_groq_with_rotation(
        lambda current_key: ChatGroq(
            model=settings.ROUTER_MODEL_NAME,
            temperature=0.0,
            timeout=30,
            max_retries=0,
            groq_api_key=current_key,
        ),
        "Summarize these query results accurately in concise natural language. Do not add facts not present "
        f"in the rows. User question: {query}\nSQL: {sql}\nRows: {compact_rows}",
    )
    return str(response.content).strip()


def run_analytical_query(query: str) -> dict:
    """Generate, validate, and execute read-only SQL over normalized records."""
    sql = ""
    try:
        sql = validate_read_only_sql(_generate_sql(query))
        with _DB_LOCK:
            connection = _build_database()
            cursor = connection.execute(sql)
            columns = [column[0] for column in cursor.description or []]
            rows = [
                {column: row[index] for index, column in enumerate(columns)}
                for row in cursor.fetchmany(_MAX_RESULT_ROWS)
            ]
        try:
            summary = _summarize(query, sql, rows)
        except Exception:
            summary = f"The query returned {len(rows)} row(s)."
        return {"sql": sql, "rows": rows, "summary": summary}
    except Exception as error:
        return {
            "sql": sql,
            "rows": [],
            "summary": f"The analytical query could not be safely completed: {error}",
        }
