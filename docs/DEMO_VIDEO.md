# Demo video script — under 2 minutes

Bounty requirement: show the actual setup, memory saving, recall in a later
session, and receipt verification using `memoria-agent receipt verify`.
One continuous terminal recording, no cuts needed beyond trimming idle time.
Total target: ~110 seconds.

## Shot list

| # | Time | Screen | Action / narration |
|---|---|---|---|
| 1 | 0:00–0:10 | Repo root in terminal | "mettle-memoria — a LangGraph starter integration for Memoria signed memory. One small agent, two separate processes." `ls` the repo, show README head. |
| 2 | 0:10–0:25 | `.env` redacted view | "Setup is one API key — MEMORIA_API_KEY from memoriaagent.site, and the MCP endpoint. That's the whole setup." Show `cat .env` with the key masked (record with key already exported in env instead — never show the real key; show `env \| grep MEMORIA_URL` only). |
| 3 | 0:25–0:55 | Session 1 run | `python -m mettle_memoria.session_debrief` — live output: extracting commitments from the synthetic salary-review debrief, 6 signed memories saved with their ids. Narrate: "The agent reads the debrief, extracts what Dana committed to, and saves each item as a signed memory. Then this process ends — nothing local remains but receipts." |
| 4 | 0:55–1:05 | Terminal pause | `ls evidence/receipts/` — six receipt files. "The memory now lives only in Memoria. Watch — brand new process." |
| 5 | 1:05–1:30 | Session 2 run | `python -m mettle_memoria.session_coach` — fresh process recalls the memories, each printed `[verified]`, answer grounded in them. Narrate: "A completely fresh process. It asks Memoria what we know about Dana — five commitments come back, every one signature-verified — and the coaching answer is built on them." |
| 6 | 1:30–1:55 | Receipt verification | `memoria-agent receipt verify evidence/receipts/mem-….json` — show `ok` lines: content sha256, Ed25519 signature, wallet signature, Merkle proof, chain anchor on Robinhood Chain. Narrate: "Every memory carries a receipt you can check without trusting Memoria at all — the signature, the Merkle proof, and the anchor transaction on Robinhood Chain." |
| 7 | 1:55–2:00 | Close | "MIT licensed, runnable in five commands — link in the README." |

## Recording notes

- Use a clean shell profile (no noisy prompt), 120–140 column terminal,
  font large enough for mobile viewing.
- **Never show the real API key.** Export it before recording; the scripts
  read it from the environment. If `.env` must appear, show only the first
  line (`MEMORIA_URL=…`).
- The coach run needs Memoria actions (1 per search). Record shot 5 once —
  do not rehearse it against the live account; rehearse with output only.
- If the run stutters, trim idle time in edit; do not cut the save or
  recall outputs themselves — the continuity of memory-id → receipt-file →
  verify is the proof chain.
- Capture at 1080p; the verification `ok` lines must be legible.

## Alternative capture path

If terminal capture is awkward, the same script works as a HyperFrames/Remotion
piece with real terminal screenshots — but a single honest asciinema-style
recording is more credible for a "real proof" judging rubric.
