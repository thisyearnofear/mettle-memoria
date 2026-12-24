"""The quantified A/B measurement — what is signed memory actually worth?

    python -m mettle_memoria.demo_battery [--evidence evidence] [--save-first]

Two arms, same six questions (scenario.BATTERY), same agent code:

- **memory on** — the coach runs in a fresh OS process per question and
  recalls what the debrief saved. Nothing is re-briefed.
- **memory off** — identical questions against an empty memory. The honest
  baseline: the agent can only say it doesn't know, or the user pays the
  re-briefing cost.

Graded deterministically: an answer passes only if the fact's keywords appear
in it, and the coach's answer template contains no hardcoded facts — passes
come from retrieval or nowhere.

Measured outputs (written to evidence/battery-results.json):

- correct answers per arm (x/6) and "unknown" refusals per arm
- memories recalled per question, and how many were signature-verified
- the re-briefing cost memory avoids: the debrief transcript's size in
  characters/words/approx-tokens plus the user turn it would take to re-enter

By default the memory-on arm does NOT re-save: the memories from the original
debrief are expected to still be there — recall across *days* is a stronger
claim than recall across minutes. Pass --save-first to run the debrief first
(fresh accounts, or to re-seed the mock store).

Backend selection follows MEMORIA_BACKEND (live default, mock for keyless
runs); the memory-off arm always uses the empty backend.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import scenario

REPO = Path(__file__).resolve().parent.parent.parent
VENV_PY = REPO / ".venv" / "bin" / "python"


def _python() -> str:
    return str(VENV_PY) if VENV_PY.exists() else sys.executable


def _run_coach(question: str, evidence_dir: Path, backend: str, store: str | None) -> dict:
    env = dict(os.environ)
    env["MEMORIA_BACKEND"] = backend
    if store:
        env["MEMORIA_MOCK_STORE"] = store
    proc = subprocess.run(
        [_python(), "-m", "mettle_memoria.session_coach",
         "--evidence", str(evidence_dir), "--question", question],
        cwd=REPO, env=env, capture_output=True, text=True, timeout=180,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"coach subprocess failed: {proc.stderr[-500:]}")
    record = json.loads((evidence_dir / "session2-recall.json").read_text())
    return record


def _run_debrief(evidence_dir: Path, backend: str, store: str | None) -> None:
    env = dict(os.environ)
    env["MEMORIA_BACKEND"] = backend
    if store:
        env["MEMORIA_MOCK_STORE"] = store
    proc = subprocess.run(
        [_python(), "-m", "mettle_memoria.session_debrief", "--evidence", str(evidence_dir)],
        cwd=REPO, env=env, capture_output=True, text=True, timeout=180,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"debrief subprocess failed: {proc.stderr[-500:]}")


def _grade(answer: str, must_include: list[str]) -> bool:
    low = answer.lower()
    return all(token in low for token in must_include)


def _is_unknown(answer: str) -> bool:
    return "no signed memory" in answer.lower()


def run_arm(backend: str, evidence_dir: Path, store: str | None) -> list[dict]:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for item in scenario.BATTERY:
        record = _run_coach(item["question"], evidence_dir, backend, store)
        answer = record.get("answer", "")
        recalled = record.get("recalled", [])
        rows.append(
            {
                "id": item["id"],
                "question": item["question"],
                "answer": answer,
                "passed": _grade(answer, item["must_include"]),
                "unknown": _is_unknown(answer),
                "recalled_count": len(recalled),
                "verified_count": sum(
                    1 for m in recalled if str(m.get("verification", "")).lower() == "verified"
                ),
            }
        )
    return rows


def summarize(rows: list[dict]) -> dict:
    return {
        "correct": sum(1 for r in rows if r["passed"]),
        "unknown": sum(1 for r in rows if r["unknown"]),
        "total": len(rows),
        "recalled_total": sum(r["recalled_count"] for r in rows),
        "verified_total": sum(r["verified_count"] for r in rows),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", default="evidence", help="evidence directory")
    parser.add_argument("--save-first", action="store_true", help="run the debrief before measuring (re-seeds the mock store / fresh accounts)")
    args = parser.parse_args()

    backend = os.environ.get("MEMORIA_BACKEND", "live")
    evidence = Path(args.evidence)
    store = str(evidence / "battery-mock-store.json") if backend == "mock" else None
    if store and Path(store).exists():
        Path(store).unlink()

    print(f"[battery] backend={backend} — measuring memory on vs memory off, {len(scenario.BATTERY)} questions per arm")
    t0 = time.time()

    if args.save_first:
        print("[battery] running debrief first to seed memory…")
        _run_debrief(evidence / "battery-debrief", backend, store)

    print("[battery] arm 1/2: memory ON — fresh process per question, recall only…")
    on_rows = run_arm(backend, evidence / "battery-on", store)
    print("[battery] arm 2/2: memory OFF — identical questions, empty memory…")
    off_rows = run_arm("empty", evidence / "battery-off", store)

    on = summarize(on_rows)
    off = summarize(off_rows)

    words = len(scenario.DEBRIEF_TRANSCRIPT.split())
    chars = len(scenario.DEBRIEF_TRANSCRIPT)
    results = {
        "backend": backend,
        "measured_at_unix": int(time.time()),
        "duration_s": round(time.time() - t0, 1),
        "memory_on": {**on, "questions": on_rows},
        "memory_off": {**off, "questions": off_rows},
        "rebriefing_cost_avoided": {
            "transcript_chars": chars,
            "transcript_words": words,
            "transcript_approx_tokens": chars // 4,
            "user_turns": 1,
            "extraction_items": len(scenario.EXTRACTIONS),
            "note": (
                "without memory, matching the memory-on arm means the user re-types "
                "the debrief context (or answers extraction questions again) in every "
                "new session; with memory the cost is zero turns"
            ),
        },
    }
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "battery-results.json").write_text(json.dumps(results, indent=2, sort_keys=True))

    print()
    print("| arm | correct | unknown | memories recalled | signature-verified |")
    print("|---|---|---|---|---|")
    print(f"| memory ON  | {on['correct']}/{on['total']} | {on['unknown']}/{on['total']} | {on['recalled_total']} | {on['verified_total']} |")
    print(f"| memory OFF | {off['correct']}/{off['total']} | {off['unknown']}/{off['total']} | {off['recalled_total']} | {off['verified_total']} |")
    print()
    print(f"[battery] re-briefing cost avoided per session: ~{chars // 4} tokens "
          f"({words} words) of user input, 1 user turn, {len(scenario.EXTRACTIONS)} re-extracted facts")
    print(f"[battery] results written to {evidence / 'battery-results.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
