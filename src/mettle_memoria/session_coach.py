"""Session 2 — the coach, in a fresh process. Proves memory crossed the restart.

    python -m mettle_memoria.session_coach [--evidence evidence]

This process shares nothing with session 1 except the Memoria account. It
recalls what the debrief saved, answers the prep question against those
signed memories, and re-verifies the receipts offline. If Memoria is empty,
the answer says so — the contrast is the demo.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import scenario
from .graphs import build_coach_graph
from .memoria_langchain import MemoriaMemory

PROJECT = "mettle-memoria"


def run(evidence_dir: Path) -> dict:
    memory = MemoriaMemory(project=PROJECT)
    graph = build_coach_graph(memory)
    result = graph.invoke({"question": scenario.COACH_QUESTION})

    evidence_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "session": "coach",
        "question": scenario.COACH_QUESTION,
        "recalled_count": len(result.get("recalled", [])),
        "recalled": result.get("recalled", []),
        "llm_used": result.get("llm", False),
    }
    (evidence_dir / "session2-recall.json").write_text(
        json.dumps(record, indent=2, sort_keys=True)
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", default="evidence", help="evidence directory")
    args = parser.parse_args()

    print("[session 2 · coach] fresh process — recalling signed memories from Memoria…")
    try:
        result = run(Path(args.evidence))
    except Exception as exc:
        print(f"coach failed: {exc}", file=sys.stderr)
        return 1

    recalled = result.get("recalled", [])
    print(f"[session 2 · coach] recalled {len(recalled)} signed memories")
    print()
    print(result["answer"])
    print()
    print(f"[session 2 · coach] recall evidence written to {args.evidence}/session2-recall.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
