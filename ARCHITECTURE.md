# Architecture

## Component overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                         main.py  (REPL)                             │
│  reads stdin → calls agent.ask(question) → prints answer to stdout  │
└──────────────────────────────┬──────────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    agent/loop.py  (KnowledgeAgent)                  │
│                                                                     │
│  1. Build messages list: [system_prompt, user_question]             │
│  2. POST to LLM API with tool definitions                           │
│  3. If response has tool_calls → dispatch to tool modules (below)   │
│     Append tool results to messages                                 │
│     Go to step 2  (repeat up to MAX_STEPS = 8)                      │
│  4. If response has no tool_calls → final answer                    │
│  5. Persist Q&A to memory                                           │
└──────┬──────────────┬────────────────────┬────────────────┬─────────┘
       │              │                    │                │
       ▼              ▼                    ▼                ▼
 retrieve_memory  query_database       web_search       read_url
       │              │                    │                │
       ▼              ▼                    ▼                ▼
┌──────────┐  ┌──────────────┐   ┌───────────────┐  ┌────────────┐
│ ChromaDB │  │   SQLite DB  │   │ DuckDuckGo /  │  │ requests + │
│ (memory) │  │ (company.db) │   │    Tavily     │  │    BS4     │
└──────────┘  │              │   └───────────────┘  └────────────┘
              │ ┌──────────┐ │
              │ │  Groq    │ │  ← second LLM call for SQL generation
              │ │ (SQL gen)│ │
              │ └──────────┘ │
              └──────────────┘
```

---

## Who controls the next step?

**The model controls routing.** The agent sends the user's question to the LLM together
with all four tool definitions. The LLM decides:

- Which tools to call (if any)
- In what order
- Whether to call multiple tools in parallel in one step

The Python loop in `loop.py` only:
1. Executes whatever tools the model requested
2. Feeds the results back
3. Enforces the step limit and SQL safety guard

There is no hard-coded `if "employee" in question → query_database` logic anywhere.

---

## Data flows

### SQL question
```
User question
  → LLM: choose query_database
  → database.py: generate SQL (second LLM call with schema in prompt)
  → Safety guard (is_read_only)
  → SQLite execute
  → Rows returned to LLM as tool result
  → LLM: synthesise plain-English answer
```

### Web question
```
User question
  → LLM: choose web_search
  → DuckDuckGo / Tavily: titles + snippets returned to LLM
  → LLM: choose read_url on top result (optional)
  → BeautifulSoup extracts page text
  → LLM: synthesise answer citing sources
```

### Memory question
```
User question
  → LLM: choose retrieve_memory
  → ChromaDB cosine similarity search over stored Q&A documents
  → Relevant past turns returned to LLM
  → LLM: answer using recalled context
```

---

## Key design decisions

| Decision | Rationale |
|---|---|
| Separate LLM call for SQL generation | Keeps the SQL prompt focused (schema + today's date only), improving accuracy |
| SQL safety guard runs before execution | Defence-in-depth; does not rely on the LLM to generate safe queries |
| Retry-on-error in `query_database` | Handles hallucinated column names; max 2 retries to bound cost |
| ChromaDB default embeddings | No extra API cost; `all-MiniLM-L6-v2` is fast and accurate enough for session memory |
| Web provider fallback | DuckDuckGo needs no key; Tavily is faster and more reliable if a key is available |
