"""
Tests for the tool-calling agent loop (agent/loop.py).
All external dependencies (OpenAI client, memory, DB, web) are mocked.
"""
from __future__ import annotations

import json
import os
from unittest.mock import MagicMock, patch

import pytest

os.environ.setdefault("LLM_API_KEY", "test-key-not-real")


# ── Helpers ────────────────────────────────────────────────────────────────────

def _make_tool_call(name: str, args: dict, call_id: str = "call_abc") -> MagicMock:
    tc = MagicMock()
    tc.id = call_id
    tc.type = "function"
    tc.function.name = name
    tc.function.arguments = json.dumps(args)
    return tc


def _make_response(content=None, tool_calls=None) -> MagicMock:
    msg = MagicMock()
    msg.role = "assistant"
    msg.content = content
    msg.tool_calls = tool_calls or []
    choice = MagicMock()
    choice.message = msg
    resp = MagicMock()
    resp.choices = [choice]
    return resp


# ── Tests ──────────────────────────────────────────────────────────────────────

@patch("agent.loop.ConversationMemory")
@patch("agent.loop.get_schema", return_value="Table: employees\nTable: projects\nTable: timesheets")
@patch("agent.loop.OpenAI")
def test_direct_answer_requires_no_tools(mock_openai_cls, _mock_schema, mock_mem_cls):
    """When the model returns a plain answer, no tools are called."""
    from agent.loop import KnowledgeAgent

    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client
    mock_client.chat.completions.create.return_value = _make_response(
        content="Python is a high-level programming language."
    )

    mock_mem = MagicMock()
    mock_mem.retrieve.return_value = []
    mock_mem_cls.return_value = mock_mem

    agent = KnowledgeAgent()
    result = agent.ask("What is Python?")

    assert "Python" in result
    # Only one LLM call was made (no tool round-trips)
    assert mock_client.chat.completions.create.call_count == 1
    # Q&A was persisted
    mock_mem.add.assert_called_once()


@patch("agent.loop.ConversationMemory")
@patch("agent.loop.get_schema", return_value="Table: employees\nTable: projects\nTable: timesheets")
@patch("agent.loop.OpenAI")
@patch("agent.loop.query_database")
def test_db_tool_call_then_answer(mock_qdb, mock_openai_cls, _mock_schema, mock_mem_cls):
    """Agent calls query_database, receives rows, then synthesises a final answer."""
    from agent.loop import KnowledgeAgent

    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client

    tc = _make_tool_call("query_database", {"question": "Who logged the most hours?"})
    mock_client.chat.completions.create.side_effect = [
        _make_response(tool_calls=[tc]),
        _make_response(content="Alice Chen logged the most hours with 52 h."),
    ]

    mock_qdb.return_value = {
        "sql": "SELECT name, SUM(hours_logged) FROM timesheets t JOIN employees e ON e.id=t.employee_id GROUP BY e.id ORDER BY 2 DESC LIMIT 1",
        "rows": [{"name": "Alice Chen", "total": 52.0}],
        "count": 1,
    }

    mock_mem = MagicMock()
    mock_mem.retrieve.return_value = []
    mock_mem_cls.return_value = mock_mem

    agent = KnowledgeAgent()
    result = agent.ask("Who logged the most hours?")

    assert "Alice" in result
    mock_qdb.assert_called_once()
    assert mock_client.chat.completions.create.call_count == 2


@patch("agent.loop.ConversationMemory")
@patch("agent.loop.get_schema", return_value="Table: employees")
@patch("agent.loop.OpenAI")
def test_memory_tool_call(mock_openai_cls, _mock_schema, mock_mem_cls):
    """Agent calls retrieve_memory and includes past context in the final answer."""
    from agent.loop import KnowledgeAgent

    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client

    tc = _make_tool_call("retrieve_memory", {"query": "overdue invoices"})
    mock_client.chat.completions.create.side_effect = [
        _make_response(tool_calls=[tc]),
        _make_response(content="Earlier you asked about employees with overdue timesheets."),
    ]

    mock_mem = MagicMock()
    mock_mem.retrieve.return_value = [
        {
            "document": "Q: Show overdue timesheets\nA: Here are three employees...",
            "timestamp": "2026-06-01T10:00:00+00:00",
            "similarity": 0.92,
        }
    ]
    mock_mem_cls.return_value = mock_mem

    agent = KnowledgeAgent()
    result = agent.ask("What did I ask about overdue items?")

    assert result  # non-empty answer
    mock_mem.retrieve.assert_called_once()


@patch("agent.loop.ConversationMemory")
@patch("agent.loop.get_schema", return_value="Table: employees")
@patch("agent.loop.OpenAI")
def test_max_steps_guard(mock_openai_cls, _mock_schema, mock_mem_cls):
    """Loop stops after MAX_STEPS and returns a fallback message."""
    from agent.loop import KnowledgeAgent, MAX_STEPS

    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client

    # Always return a tool call — never a final answer
    tc = _make_tool_call("web_search", {"query": "something"})
    mock_client.chat.completions.create.return_value = _make_response(tool_calls=[tc])

    mock_mem = MagicMock()
    mock_mem.retrieve.return_value = []
    mock_mem_cls.return_value = mock_mem

    with patch("agent.loop.web_search", return_value=[]):
        agent = KnowledgeAgent()
        result = agent.ask("Infinite loop question")

    assert mock_client.chat.completions.create.call_count == MAX_STEPS
    assert "step" in result.lower() or "limit" in result.lower() or "maximum" in result.lower()
