# Knowledge Agent

A terminal-based AI research assistant that answers questions by combining:

- **SQL database** — employee / project / timesheet data queried via natural language
- **Web search** — DuckDuckGo / Tavily for current or external information
- **Conversation memory** — past Q&A stored and retrieved by semantic similarity (ChromaDB)
- **LLM synthesis** — any OpenAI-compatible API (Groq, Cerebras, OpenRouter, Gemini, etc.)

The agent runs a tool-calling loop: the model decides which tools to use, executes them, and synthesises a final grounded answer.

---

## Project structure

```
knowledge-agent/
├── agent/
│   ├── database.py     # Text-to-SQL + read-only safety guard + retry
│   ├── loop.py         # Tool-calling agent loop (LLM decides routing)
│   ├── memory.py       # ChromaDB semantic memory
│   └── web.py          # web_search + read_url
├── tests/
│   ├── test_sql_guard.py    # SQL safety guard tests (11 cases)
│   ├── test_agent_loop.py   # Mocked LLM loop tests (4 cases)
│   └── test_database.py     # SQL execution tests (10 cases)
├── main.py             # REPL entry point
├── seed.py             # Creates and seeds the SQLite database
├── requirements.txt
├── .env.example        # Copy this to .env and add your API key
├── README.md
├── SCHEMA.md           # Database schema and design rationale
├── ARCHITECTURE.md     # System architecture and data flows
└── DESIGN.md           # Design decisions and tradeoffs
```

---

## Setup — step by step

### Step 1: Prerequisites

- Python 3.11 or newer
- A free LLM API key (see options below)

### Step 2: Clone the repo

```bash
git clone https://github.com/malika-dev-del/AI-Assesment-
cd AI-Assesment-
```

### Step 3: Create a virtual environment

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

### Step 4: Install dependencies

```bash
pip install -r requirements.txt
```

> **Note:** On first run ChromaDB will download the `all-MiniLM-L6-v2` embedding model (~80 MB) to `~/.cache/chroma`. This is a one-time download.

### Step 5: Configure your API key

```bash
cp .env.example .env
```

Open `.env` and fill in your key. Supported providers (all free):

| Provider | Sign up | Base URL | Model |
|---|---|---|---|
| **Cerebras** (recommended) | cloud.cerebras.ai | `https://api.cerebras.ai/v1` | `gpt-oss-120b` |
| **Groq** | console.groq.com | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` |
| **OpenRouter** | openrouter.ai | `https://openrouter.ai/api/v1` | `meta-llama/llama-3.3-70b-instruct:free` |
| **Gemini** | aistudio.google.com | `https://generativelanguage.googleapis.com/v1beta/openai/` | `gemini-2.0-flash` |

Example `.env`:
```
LLM_API_KEY=your_key_here
LLM_BASE_URL=https://api.cerebras.ai/v1
LLM_MODEL=gpt-oss-120b
```

Optionally add a Tavily key for better web search (falls back to DuckDuckGo if not set):
```
TAVILY_API_KEY=your_tavily_key_here
```

### Step 6: Seed the database

```bash
python seed.py
```

Creates `data/company.db` with:
- 20 employees across 5 departments
- 10 projects with different technology stacks and statuses
- ~450 timesheet rows spanning the past 28 days

### Step 7: Run the agent

```bash
python main.py
```

Type `exit` or press `Ctrl+C` to quit.

---

## Example questions to try

### SQL only
```
Which employees logged more than 40 hours last week?
List all projects with no time logged in the past 14 days.
Show the top 5 employees by total hours logged this month.
Which department has the highest average hourly rate?
How many hours has each project accumulated in total?
```

### SQL + Web
```
For our most active project, find any recent news about its technology stack.
Which project uses Python and FastAPI — are there any known vulnerabilities?
```

### Web only
```
What are the latest best practices for building REST APIs with FastAPI?
What is the current state of Kubernetes in 2025?
```

### Memory (ask after any other question)
```
What did I ask you earlier about employees?
Can you remind me what we discussed about projects?
```

---

## Running tests

No API key needed — all external calls are mocked.

```bash
pytest tests/ -v
```

Expected output: **25 passed**

---

## How it works

1. User asks a question in the terminal REPL
2. The question is sent to the LLM along with 4 tool definitions and the DB schema
3. The LLM decides which tools to call (if any) — `query_database`, `web_search`, `read_url`, or `retrieve_memory`
4. Each tool call is executed and the result is fed back to the LLM
5. Steps 3–4 repeat until the LLM returns a final answer (max 8 steps)
6. The answer is printed with any SQL queries shown and web sources cited
7. The Q&A pair is saved to ChromaDB for future memory retrieval
