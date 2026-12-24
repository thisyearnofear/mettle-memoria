"""Offline A/B battery test — the quantified demo, runnable with zero keys.

Uses the local file-backed mock backend (MEMORIA_BACKEND=mock), so this test
needs no Memoria account, no API key and no network, yet exercises the real
demo path: debrief subprocess saves, fresh coach subprocess per question
recalls across the process boundary, grading is deterministic.

The live evidence (signed memories, verified receipts) is produced by the
same code with MEMORIA_BACKEND=live — see evidence/battery-results.json.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VENV_PY = REPO / ".venv" / "bin" / "python"


def test_battery_memory_on_vs_off(tmp_path):
    python = str(VENV_PY) if VENV_PY.exists() else sys.executable
    env = dict(os.environ)
    env["MEMORIA_BACKEND"] = "mock"
    proc = subprocess.run(
        [python, "-m", "mettle_memoria.demo_battery", "--save-first", "--evidence", str(tmp_path)],
        cwd=REPO, env=env, capture_output=True, text=True, timeout=600,
    )
    assert proc.returncode == 0, proc.stderr

    results = json.loads((tmp_path / "battery-results.json").read_text())

    on = results["memory_on"]
    off = results["memory_off"]

    # memory on: every question answered correctly from recall, nothing unknown
    assert on["correct"] == on["total"], (
        "memory-on arm should answer every question from recall: "
        + json.dumps([q for q in on["questions"] if not q["passed"]], indent=2)
    )
    assert on["unknown"] == 0
    assert on["recalled_total"] > 0

    # memory off: nothing correct, every answer an honest unknown
    assert off["correct"] == 0
    assert off["unknown"] == off["total"]
    assert off["recalled_total"] == 0

    # the re-briefing cost memory avoids is quantified
    cost = results["rebriefing_cost_avoided"]
    assert cost["transcript_approx_tokens"] > 100
    assert cost["user_turns"] >= 1

    # grading honesty: the pass must come from retrieval, and the memory-off
    # arm proves the coach template carries no hardcoded facts (else it would
    # score correct answers there too)
    for q in off["questions"]:
        assert not q["passed"]
