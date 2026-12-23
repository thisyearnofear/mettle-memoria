"""Session 1 — the debrief. Run it, then end the process; memory survives in Memoria.

    python -m mettle_memoria.session_debrief [--evidence evidence]

Extracts what the debrief established, saves each item as a signed Memoria
memory, fetches each receipt, and writes them under evidence/receipts/ plus a
session manifest. The counterpart facts then exist only in Memoria — nothing
is written locally except the receipts that prove it.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import scenario
from .graphs import build_debrief_graph
from .memoria_langchain import MemoriaMemory

PROJECT = "mettle-memoria"


def run(evidence_dir: Path) -> dict:
    memory = MemoriaMemory(project=PROJECT)
    graph = build_debrief_graph(memory)
    result = graph.invoke({"transcript": scenario.DEBRIEF_TRANSCRIPT})

    receipts_dir = evidence_dir / "receipts"
    receipts_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "session": "debrief",
        "counterpart": scenario.COUNTERPART,
        "topic": scenario.TOPIC,
        "project": PROJECT,
        "saved_at_unix": int(time.time()),
        "memories": [],
    }
    for entry in result["receipts"]:
        memory_id = entry["memory_id"]
        path = receipts_dir / f"{memory_id}.json"
        path.write_text(json.dumps(entry["receipt"], indent=2, sort_keys=True))
        manifest["memories"].append(
            {"memory_id": memory_id, "receipt_file": str(path)}
        )

    (evidence_dir / "session1-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True)
    )
    return {"result": result, "manifest": manifest}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", default="evidence", help="evidence directory")
    args = parser.parse_args()

    print(f"[session 1 · debrief] extracting commitments from transcript…")
    try:
        out = run(Path(args.evidence))
    except Exception as exc:
        print(f"debrief failed: {exc}", file=sys.stderr)
        return 1

    saved = out["result"]["saved"]
    print(f"[session 1 · debrief] saved {len(saved)} signed memories to Memoria:")
    for entry in saved:
        mid = entry["result"].get("memory_id") if isinstance(entry["result"], dict) else "?"
        print(f"  - {mid}: {entry['note'][:80]}")
    print(f"[session 1 · debrief] receipts written under {args.evidence}/receipts/")
    print("[session 1 · debrief] process ends — nothing is stored locally but receipts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
