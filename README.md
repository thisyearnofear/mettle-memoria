# mettle-memoria

**LangGraph starter integration for [Memoria](https://www.memoriaagent.site) signed agent memory** — built around a small, useful demo agent: *remember what your negotiation counterpart committed to, and prove it cryptographically*.

Memoria is a hosted, signed, permissioned memory service for AI agents. Its official docs cover Claude Code, Claude Desktop, Cursor, VS Code, and plain Python. **This repo is the missing LangGraph integration**: a reusable memory-tool layer plus a working two-session agent that saves in one process, restarts, recalls in another, and verifies every memory offline with `memoria-agent receipt verify`.

## The demo agent: counterpart memory

High-stakes conversations — a salary review, a renewal, a difficult partner talk — span multiple sessions. Preparation, the conversation itself, and the debrief happen days apart, in separate processes. If the agent forgets what the counterpart committed to, every session starts cold.

The demo uses a fully synthetic scenario (`src/mettle_memoria/scenario.py`): a salary review with your manager Dana. Nothing real is ever sent to the hosted memory service.

**Session 1 — debrief** (`python -m mettle_memoria.session_debrief`):
A LangGraph agent reads the debrief transcript, extracts what was established (commitments, assumptions, constraints), and saves each item to Memoria as a signed memory with topic `counterparts/dana-whitfield--meridianlabs`. Each `save_memory` returns a signed receipt; the agent fetches receipts and writes them to `evidence/receipts/`. The process then exits. **Nothing about Dana exists locally** — only the receipts that prove what was saved.

**Restart.** New process, no shared state, no local database.

**Session 2 — coach** (`python -m mettle_memoria.session_coach`):
A fresh LangGraph agent is asked *"My salary review with Dana is tomorrow — what should I watch for?"* Before answering, it recalls the signed memories from Memoria and grounds its answer in them — citing each memory with its signature-verification status. The memory crossed the process boundary.

**Verification** — every receipt is checked **without trusting or calling Memoria**:
- SHA-256 of the signed content
- Memoria's Ed25519 signature over the content
- the wallet's EIP-712 signature and recovered address
- the Merkle proof up to the batch root
- the `Anchored(batch, root)` event on Robinhood Chain, read from a public RPC

```bash
memoria-agent receipt verify evidence/receipts/mem-xxxxxxxx.json
```

## Quickstart

```bash
git clone https://github.com/thisyearnofear/mettle-memoria.git && cd mettle-memoria
uv venv && uv pip install -e ".[dev]"

# 1. Get a Memoria API key: sign up at https://www.memoriaagent.site
export MEMORIA_API_KEY=mem_...
export MEMORIA_URL=https://www.memoriaagent.site   # default

# 2. Session 1 — debrief saves signed memories, process exits
.venv/bin/python -m mettle_memoria.session_debrief

# 3. Session 2 — a fresh process recalls them before coaching
.venv/bin/python -m mettle_memoria.session_coach

# 4. Verify a receipt offline (needs the npm CLI once: npm i -g memoria-agent)
memoria-agent receipt verify evidence/receipts/<memory-id>.json

# 5. Cross-run memory test — two real OS processes
.venv/bin/python -m pytest tests/ -v
```

Optional: set `OPENAI_API_KEY` (and optionally `OPENAI_BASE_URL` for a compatible endpoint) to have the coach answer with an LLM. Without it the coach uses a deterministic memory-citing template — the memory round-trip being demonstrated is identical either way.

## The LangGraph integration (the reusable piece)

`src/mettle_memoria/memoria_langchain.py` is what you copy into your own agent:

```python
from mettle_memoria.memoria_langchain import MemoriaMemory

memory = MemoriaMemory(project="my-project")

# 1. Direct sync facade
memory.save_sync("Acme renews March 1.", reason="Signed renewal email.",
                 topic="customers/acme", confidence="high")
memories = memory.recall_sync("When does Acme renew?")

# 2. LangChain tools for any LangGraph ToolNode or react agent
tools = memory.tools()   # memoria_save, memoria_recall, memoria_receipt
```

`src/mettle_memoria/memoria_client.py` underneath is a thin async wrapper over the official `mcp` Python client, speaking streamable HTTP to `https://www.memoriaagent.site/mcp` with a bearer key. The demo graphs in `src/mettle_memoria/graphs.py` show both nodes calling the sync facade directly and how receipts are collected per save.

## Verified evidence

The `evidence/` directory is the proof chain, committed rather than described:

- `evidence/receipts/` — 18 signed memory receipts from live runs against the
  production service, each refetched after the hourly anchor batch. Every one
  passes **every** offline check with the official CLI: content SHA-256,
  Memoria's Ed25519 signature, the Merkle leaf and proof up to the batch root,
  and the `Anchored` transaction on Robinhood Chain (batch 7, anchor contract
  `0x5448de534d32f4db91cbada42b6971290e9298aa`).
- `evidence/transcripts/verify-*.txt` — the verbatim `memoria-agent receipt
  verify` output per receipt.
- `evidence/transcripts/pytest-cross-run.txt` — the passing two-process test
  run (save in session 1, recall in a fresh session 2, offline receipt
  verification).
- `evidence/session1-manifest.json`, `evidence/session2-recall.json` — the
  memory ids saved in session 1 and what the fresh process recalled.

Reproduce any of it: `memoria-agent receipt verify evidence/receipts/<id>.json`.
macOS note: the Python verifier needs certifi's root bundle for the chain RPC
(`export SSL_CERT_FILE=$(python -m certifi)`); the npm CLI verifier is
unaffected.

## Layout

| Path | What it is |
|---|---|
| `src/mettle_memoria/memoria_client.py` | async MCP client for Memoria (save/find/list/get_receipt) |
| `src/mettle_memoria/memoria_langchain.py` | the reusable LangChain/LangGraph integration — copy this |
| `src/mettle_memoria/graphs.py` | the two-session demo agents (debrief saves, coach recalls) |
| `src/mettle_memoria/scenario.py` | synthetic Dana salary-review fixture |
| `src/mettle_memoria/session_debrief.py` | session 1 CLI |
| `src/mettle_memoria/session_coach.py` | session 2 CLI |
| `src/mettle_memoria/vendor/receipts.py` | offline receipt verifier, vendored MIT from Memoria upstream |
| `tests/test_cross_run.py` | two-process memory round-trip + offline receipt verification |
| `evidence/` | committed receipts, recall records, verification transcripts |

## License

MIT — see [LICENSE](LICENSE). `vendor/receipts.py` is vendored verbatim from [thervee/memoria](https://github.com/thervee/memoria) (also MIT); see `src/mettle_memoria/vendor/NOTICE`.
