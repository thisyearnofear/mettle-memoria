"""Cross-run memory test — the core bounty evidence.

Two real OS processes, sharing nothing but the Memoria account:

1. session_debrief saves signed memories and receipts, then exits.
2. session_coach starts fresh, recalls those memories across the process
   boundary, and grounds its answer in them.
3. Every receipt verifies offline (content hash, Ed25519 signature, EIP-712
   wallet signature, Merkle proof, chain anchor once batched).

Requires MEMORIA_API_KEY with write access (the public demo keys are
read-only and correctly skip). Chain anchoring is hourly, so receipts saved
moments ago verify their cryptographic layers immediately and pick up the
chain layer after the batch posts.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# macOS Python often lacks root certs for urllib; point the vendored verifier
# at certifi's bundle so the chain check can reach the Robinhood Chain RPC.
try:
    import certifi

    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
except ImportError:
    pass

REPO = Path(__file__).resolve().parent.parent
EVIDENCE = REPO / "evidence"
VENV_PY = REPO / ".venv" / "bin" / "python"

pytestmark = pytest.mark.skipif(
    not os.environ.get("MEMORIA_API_KEY"),
    reason="MEMORIA_API_KEY not set — needs a writable Memoria agent key",
)


def _run_module(module: str) -> subprocess.CompletedProcess:
    python = str(VENV_PY) if VENV_PY.exists() else sys.executable
    return subprocess.run(
        [python, "-m", module, "--evidence", str(EVIDENCE)],
        cwd=REPO, capture_output=True, text=True, timeout=180,
    )


def test_save_in_one_process_recall_in_another():
    # --- session 1: debrief saves, process exits ---------------------------
    debrief = _run_module("mettle_memoria.session_debrief")
    assert debrief.returncode == 0, debrief.stderr
    manifest_path = EVIDENCE / "session1-manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text())
    assert len(manifest["memories"]) >= 5, "expected all extractions saved"

    # --- every receipt verifies offline ------------------------------------
    sys.path.insert(0, str(REPO / "src" / "mettle_memoria" / "vendor"))
    import receipts as receipt_verifier  # noqa: E402  (vendored module path)

    for entry in manifest["memories"]:
        receipt = json.loads(Path(entry["receipt_file"]).read_text())
        outcome = receipt_verifier.verify_receipt(receipt)
        assert outcome["ok"], (
            f"receipt {entry['memory_id']} failed offline verification: "
            + json.dumps(outcome["checks"], indent=2)
        )

    # --- session 2: fresh process recalls and uses the memory --------------
    coach = _run_module("mettle_memoria.session_coach")
    assert coach.returncode == 0, coach.stderr
    record = json.loads((EVIDENCE / "session2-recall.json").read_text())
    assert record["recalled_count"] >= 5

    notes = " ".join(m.get("note", "") for m in record["recalled"])
    assert "leveling rubric" in notes, "commitment memory did not cross the restart"
    # the answer must actually use the memory, not just recall it
    assert "leveling rubric" in coach.stdout or "rubric" in coach.stdout
