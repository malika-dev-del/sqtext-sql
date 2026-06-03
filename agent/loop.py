"""
Tool-calling agent loop.

Flow per question:
  1. Build messages (system prompt + user question).
  2. Call LLM with four tool definitions.
  3. If model returns tool_calls -> execute each, append results, loop.
  4. If model returns plain text -> that is the final answer.
  5. Persist the Q&A pair to memory.
"""
from __future__ import annotations

import json
import os
import time
from datetime import date
from typing import Any

from openai import OpenAI
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

from .database import get_schema, query_database
from .memory import ConversationMemory
from .web import read_url, web_search

console = Console()
MAX_STEPS = 8

# ── Tool schemas exposed to the model ─────────────────────────────────────────

_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "retrieve_memory",
            "description": (
                "Search past Q&A conversations for relevant context. "
                "Use when the user asks a follow-up question, references something discussed "
                "before, or says 'what did I ask about X'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search terms to find relevant past conversations",
                    }
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_database",
            "description": (
                "Query the company SQLite database (employees, projects, timesheets) "
                "using natural language. Converts the question to SQL, validates safety, "
                "executes it, and returns the rows."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "description": "Natural-language question about company data",
                    }
                },
                "required": ["question"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the web for current information, news, or external data "
                "not available in the database. Returns titles, URLs, and snippets."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Web search query",
                    }
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_url",
            "description": (
                "Fetch the full text content of a specific web page URL. "
                "Use after web_search when you need deeper details from a result."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "The URL to read",
                    }
                },
                "required": ["url"],
            },
        },
    },
]

_SYSTEM_TEMPLATE = """\
You are a research assistant with access to four tools:

1. **retrieve_memory** -- recall relevant past Q&A pairs from this session.
2. **query_database** -- query the company's employee / project / timesheet SQLite database.
3. **web_search** -- search the web for current or external information.
4. **read_url** -- read the full text of a specific web page.

Database schema:
{schema}

Guidelines:
- Questions about employees, projects, or logged hours -> use query_database.
- Questions requiring current/external info -> use web_search, then read_url if needed.
- Follow-up questions or "what did I ask about X" -> use retrieve_memory first.
- Complex questions may require several tools in sequence.
- Always explain results in plain language.
- Cite web sources (title + URL) in your final answer when you use web data.
- Today's date: {today}
"""


class KnowledgeAgent:
    def __init__(self) -> None:
        self._memory = ConversationMemory()
        schema = get_schema()
        self._system_prompt = _SYSTEM_TEMPLATE.format(
            schema=schema,
            today=date.today().isoformat(),
        )
        self._client = OpenAI(
            api_key=os.environ["LLM_API_KEY"],
            base_url=os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1"),
        )
        self._model = os.environ.get("LLM_MODEL", "llama-3.3-70b-versatile")

    # ── Public API ─────────────────────────────────────────────────────────────

    def ask(self, question: str) -> str:
        """Run the full tool-calling loop for one user question. Prints as it goes."""
        messages: list[dict] = [
            {"role": "system", "content": self._system_prompt},
            {"role": "user", "content": question},
        ]
        web_sources: list[dict[str, str]] = []
        answer = ""

        for _step in range(MAX_STEPS):
            response = self._call_llm(messages)
            if isinstance(response, str):
                answer = response
                break

            msg = response.choices[0].message

            # Build dict representation for message history
            msg_dict: dict[str, Any] = {
                "role": "assistant",
                "content": msg.content,
            }
            if msg.tool_calls:
                msg_dict["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ]
            messages.append(msg_dict)

            if not msg.tool_calls:
                answer = msg.content or ""
                break

            # Execute every tool call the model requested
            for tc in msg.tool_calls:
                name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}
                result = self._dispatch(name, args, web_sources)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(result, default=str),
                })
        else:
            answer = "Reached the maximum step limit without a final answer."

        self._render_answer(answer, web_sources)
        if answer:
            self._memory.add(question, answer)
        return answer

    # ── LLM call with 429 retry ────────────────────────────────────────────────

    def _call_llm(self, messages: list) -> Any:
        """Call the LLM, retrying up to 3 times on 429 rate-limit errors."""
        for attempt in range(4):
            try:
                return self._client.chat.completions.create(
                    model=self._model,
                    messages=messages,
                    tools=_TOOLS,
                    tool_choice="auto",
                    temperature=0.3,
                    max_tokens=2048,
                )
            except Exception as exc:
                msg = str(exc)
                if "429" in msg and attempt < 3:
                    wait = 30 + attempt * 15
                    console.print(f"  [yellow]Rate limited — waiting {wait}s before retry ({attempt + 1}/3)...[/yellow]")
                    time.sleep(wait)
                else:
                    return f"I encountered an API error: {exc}"
        return "Failed after retries."

    # ── Tool dispatcher ────────────────────────────────────────────────────────

    def _dispatch(
        self, name: str, args: dict, web_sources: list
    ) -> Any:
        if name == "retrieve_memory":
            query = args.get("query", "")
            console.print(f"\n  [bold cyan]-> retrieve_memory[/bold cyan]: {query!r}")
            results = self._memory.retrieve(query)
            if results:
                console.print(f"  [dim]  Found {len(results)} relevant memory item(s)[/dim]")
            else:
                console.print("  [dim]  No relevant memories found[/dim]")
            return results

        if name == "query_database":
            question = args.get("question", "")
            console.print(f"\n  [bold cyan]-> query_database[/bold cyan]: {question!r}")
            result = query_database(question)
            if "sql" in result:
                console.print(
                    Syntax(result["sql"], "sql", theme="monokai", word_wrap=True)
                )
            if "error" in result:
                console.print(f"  [red]  DB error: {result['error']}[/red]")
            elif "rows" in result:
                _render_rows(result["rows"])
            return result

        if name == "web_search":
            query = args.get("query", "")
            console.print(f"\n  [bold cyan]-> web_search[/bold cyan]: {query!r}")
            results = web_search(query)
            for r in results:
                if r.get("url"):
                    web_sources.append({"title": r.get("title", r["url"]), "url": r["url"]})
            console.print(f"  [dim]  {len(results)} result(s) returned[/dim]")
            return results

        if name == "read_url":
            url = args.get("url", "")
            console.print(f"\n  [bold cyan]-> read_url[/bold cyan]: {url}")
            return read_url(url)

        return {"error": f"Unknown tool: {name}"}

    # ── Rendering ──────────────────────────────────────────────────────────────

    def _render_answer(self, answer: str, web_sources: list) -> None:
        console.print(
            Panel(
                answer,
                title="[bold green]Answer[/bold green]",
                border_style="green",
                padding=(1, 2),
            )
        )
        if web_sources:
            console.print("[bold]Sources:[/bold]")
            seen: set = set()
            for s in web_sources:
                url = s["url"]
                if url not in seen:
                    seen.add(url)
                    console.print(f"  * {s['title']} -- {url}")


# ── Helper ─────────────────────────────────────────────────────────────────────

def _render_rows(rows: list) -> None:
    if not rows:
        console.print("  [dim]  (query returned 0 rows)[/dim]")
        return
    table = Table(box=box.SIMPLE_HEAVY, show_header=True, header_style="bold magenta")
    for col in rows[0]:
        table.add_column(str(col), overflow="fold")
    display = rows[:15]
    for row in display:
        table.add_row(*[str(v) for v in row.values()])
    if len(rows) > 15:
        table.add_row(*["..." for _ in rows[0]])
        console.print(f"  [dim]  (showing first 15 of {len(rows)} rows)[/dim]")
    console.print(table)
