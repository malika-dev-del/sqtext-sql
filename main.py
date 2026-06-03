#!/usr/bin/env python3
"""Knowledge Agent — terminal REPL entry point."""
import os
import sys

from dotenv import load_dotenv

load_dotenv(override=True)

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

console = Console()


def _check_env() -> bool:
    if not os.environ.get("LLM_API_KEY"):
        console.print(
            "[red]Error:[/red] LLM_API_KEY is not set.\n"
            "Copy [bold].env.example[/bold] to [bold].env[/bold] and fill in your key."
        )
        return False
    db = os.path.join(os.path.dirname(__file__), "data", "company.db")
    if not os.path.exists(db):
        console.print(
            "[red]Error:[/red] Database not found at data/company.db\n"
            "Run [bold]python seed.py[/bold] first to create and seed the database."
        )
        return False
    return True


def main() -> None:
    console.print(
        Panel.fit(
            "[bold cyan]Knowledge Agent[/bold cyan]\n"
            "[dim]Terminal research assistant — SQL · Web · Memory[/dim]\n"
            "[dim]Type [bold]exit[/bold] or press Ctrl+C to quit[/dim]",
            border_style="cyan",
        )
    )

    if not _check_env():
        sys.exit(1)

    from agent.loop import KnowledgeAgent

    try:
        agent = KnowledgeAgent()
    except Exception as exc:
        console.print(f"[red]Failed to initialise agent:[/red] {exc}")
        sys.exit(1)

    console.print("[dim]Agent ready. ChromaDB embeddings loaded.[/dim]\n")

    while True:
        try:
            question = Prompt.ask("[bold blue]You[/bold blue]")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Goodbye![/dim]")
            break

        question = question.strip()
        if not question:
            continue
        if question.lower() in {"exit", "quit", "bye", "q"}:
            console.print("[dim]Goodbye![/dim]")
            break

        agent.ask(question)


if __name__ == "__main__":
    main()
