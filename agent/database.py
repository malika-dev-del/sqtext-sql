"""SQLite access with text-to-SQL generation and a strict read-only safety guard."""
from __future__ import annotations
import os
import re
import sqlite3
from datetime import date
from typing import Any

import sqlparse
from openai import OpenAI

_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
DB_PATH = os.path.join(_DATA_DIR, "company.db")

_DANGEROUS = [
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE",
    "TRUNCATE", "REPLACE", "GRANT", "REVOKE", "EXEC", "EXECUTE",
    "ATTACH", "DETACH", "PRAGMA",
]

_llm: OpenAI | None = None


def _client() -> OpenAI:
    global _llm
    if _llm is None:
        _llm = OpenAI(
            api_key=os.environ["LLM_API_KEY"],
            base_url=os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
        )
    return _llm


# ── Schema ────────────────────────────────────────────────────────────────────

def get_schema() -> str:
    """Return a human-readable schema string with row counts."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tables = [r[0] for r in cur.fetchall()]
    parts: list[str] = []
    for table in tables:
        cur.execute(f"PRAGMA table_info({table})")
        cols = cur.fetchall()
        col_defs = ", ".join(f"{c[1]} {c[2]}" for c in cols)
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        count = cur.fetchone()[0]
        parts.append(f"Table: {table} ({count} rows)\nColumns: {col_defs}")
    cur.execute(
        "SELECT sql FROM sqlite_master WHERE type='trigger' OR "
        "(type='table' AND sql LIKE '%FOREIGN KEY%') ORDER BY name"
    )
    conn.close()
    schema = "\n\n".join(parts)
    schema += (
        "\n\nRelationships:\n"
        "  timesheets.employee_id -> employees.id\n"
        "  timesheets.project_id -> projects.id"
    )
    return schema


# ── Safety guard ──────────────────────────────────────────────────────────────

def is_read_only(sql: str) -> tuple[bool, str]:
    """Return (is_safe, reason). Rejects anything that is not a single SELECT."""
    sql = _strip_fences(sql)

    statements = [s for s in sqlparse.split(sql) if s.strip()]
    if len(statements) != 1:
        return False, f"Expected 1 statement, got {len(statements)} — multi-statement queries not allowed"

    stmt_type = sqlparse.parse(statements[0])[0].get_type()
    if stmt_type != "SELECT":
        return False, f"Statement type '{stmt_type}' is not allowed; only SELECT is permitted"

    sql_upper = sql.upper()
    for kw in _DANGEROUS:
        if re.search(r"\b" + kw + r"\b", sql_upper):
            return False, f"Dangerous keyword '{kw}' detected in query"

    return True, ""


def _strip_fences(raw: str) -> str:
    """Remove markdown code fences that the LLM sometimes adds."""
    s = raw.strip()
    s = re.sub(r"^```(?:sql)?\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"```\s*$", "", s).strip()
    return s


# ── SQL generation ────────────────────────────────────────────────────────────

def generate_sql(question: str, schema: str, prior_error: str | None = None) -> str:
    """Ask the LLM to write a SELECT query for the given question."""
    system = (
        "You are a SQLite expert. Write a single, read-only SELECT query to answer "
        "the question below. Return ONLY the raw SQL — no explanation, no markdown fences.\n\n"
        f"Schema:\n{schema}\n\n"
        f"Today's date: {date.today().isoformat()}\n"
        "Dates are stored as TEXT in ISO-8601 format (YYYY-MM-DD).\n"
        "Use date('now') for SQLite date arithmetic."
    )
    user_msg = question
    if prior_error:
        user_msg = (
            f"{question}\n\n"
            f"The previous attempt produced this error: {prior_error}\n"
            "Please correct the query and try again."
        )
    resp = _client().chat.completions.create(
        model=os.environ.get("LLM_MODEL", "llama-3.3-70b-versatile"),
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user_msg},
        ],
        temperature=0,
    )
    return _strip_fences(resp.choices[0].message.content or "")


# ── Execution ─────────────────────────────────────────────────────────────────

def execute_sql(sql: str, db_path: str = DB_PATH) -> list[dict[str, Any]]:
    """Run a SELECT query and return results as a list of dicts."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(sql)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


# ── Public entry point ────────────────────────────────────────────────────────

def query_database(question: str, max_retries: int = 2) -> dict:
    """
    Full text-to-SQL pipeline with safety guard and retry on execution error.

    Returns a dict with keys: sql, rows, count  — or  sql, error  on failure.
    """
    schema = get_schema()
    prior_error: str | None = None

    for attempt in range(max_retries + 1):
        sql = generate_sql(question, schema, prior_error=prior_error)

        safe, reason = is_read_only(sql)
        if not safe:
            return {"sql": sql, "error": f"Unsafe SQL rejected: {reason}"}

        try:
            rows = execute_sql(sql)
            result: dict[str, Any] = {"sql": sql, "rows": rows, "count": len(rows)}
            if attempt > 0:
                result["note"] = f"Succeeded on retry {attempt}"
            return result
        except Exception as exc:
            prior_error = str(exc)
            if attempt == max_retries:
                return {
                    "sql": sql,
                    "error": f"Execution failed after {attempt + 1} attempt(s): {prior_error}",
                }

    return {"error": "Unexpected failure in query_database"}
