"""Tests for the SQL read-only safety guard in agent/database.py."""
import pytest
from agent.database import is_read_only


# ── Safe queries ───────────────────────────────────────────────────────────────

def test_plain_select_is_safe():
    sql = "SELECT * FROM employees WHERE department = 'Engineering'"
    ok, reason = is_read_only(sql)
    assert ok, reason


def test_select_with_join_is_safe():
    sql = (
        "SELECT e.name, SUM(t.hours_logged) "
        "FROM timesheets t JOIN employees e ON e.id = t.employee_id "
        "GROUP BY e.id ORDER BY 2 DESC LIMIT 5"
    )
    ok, reason = is_read_only(sql)
    assert ok, reason


def test_select_with_subquery_is_safe():
    sql = (
        "SELECT * FROM employees "
        "WHERE id IN (SELECT employee_id FROM timesheets WHERE hours_logged > 8)"
    )
    ok, reason = is_read_only(sql)
    assert ok, reason


def test_markdown_fenced_select_is_safe():
    sql = "```sql\nSELECT id, name FROM projects WHERE status = 'active'\n```"
    ok, reason = is_read_only(sql)
    assert ok, reason


# ── Rejected queries ───────────────────────────────────────────────────────────

def test_insert_is_rejected():
    sql = "INSERT INTO employees (name, email) VALUES ('Hacker', 'h@x.io')"
    ok, reason = is_read_only(sql)
    assert not ok
    assert reason


def test_update_is_rejected():
    sql = "UPDATE employees SET salary = 0 WHERE 1=1"
    ok, reason = is_read_only(sql)
    assert not ok


def test_delete_is_rejected():
    sql = "DELETE FROM timesheets WHERE 1=1"
    ok, reason = is_read_only(sql)
    assert not ok


def test_drop_is_rejected():
    sql = "DROP TABLE employees"
    ok, reason = is_read_only(sql)
    assert not ok


def test_alter_is_rejected():
    sql = "ALTER TABLE employees ADD COLUMN secret TEXT"
    ok, reason = is_read_only(sql)
    assert not ok


def test_multiple_statements_rejected():
    sql = "SELECT * FROM employees; DROP TABLE employees"
    ok, reason = is_read_only(sql)
    assert not ok
    assert "1" not in reason or "statement" in reason.lower()


def test_select_with_embedded_drop_rejected():
    # Rare but possible: comment injection
    sql = "SELECT * FROM employees -- DROP TABLE employees"
    # The DROP is inside a comment, so sqlparse may not catch it as a keyword
    # but our regex would match the word DROP
    ok, reason = is_read_only(sql)
    # Behaviour: our keyword scan catches DROP anywhere in the string
    # (including in comments) — this is intentionally strict
    assert not ok


def test_create_is_rejected():
    sql = "CREATE TABLE evil (id INTEGER)"
    ok, reason = is_read_only(sql)
    assert not ok


def test_exec_is_rejected():
    sql = "EXEC sp_executesql N'DROP TABLE employees'"
    ok, reason = is_read_only(sql)
    assert not ok
