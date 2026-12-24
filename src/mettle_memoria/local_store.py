"""Local file-backed stand-in for Memoria — zero-key development and judge preview.

`LocalMemoryStore` implements the same duck-typed interface as `MemoriaMemory`
(save_sync / recall_sync / receipt_sync / tools) against a JSON file, so the
whole demo — including the cross-process restart story — runs with no API key,
no account and no network. It exists for two reasons:

1. Judges can run the entire demo offline before deciding whether to spend
   one minute creating a key for the live verification path.
2. Development doesn't burn hosted-service actions.

It is honestly labeled everywhere: memories are marked
``verification: "local-mock (unsigned)"`` and receipts are marked ``mock:
true`` — nothing here is cryptographic evidence. The bounty evidence in
``evidence/`` comes from live runs against the real service only.

Backend selection (see backend.py):

    MEMORIA_BACKEND=live   real Memoria account (default)
    MEMORIA_BACKEND=mock   this file-backed store, shared across processes
    MEMORIA_BACKEND=empty  always-empty store — the no-memory arm of the A/B demo
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from pathlib import Path
from typing import Any

DEFAULT_STORE = ".memoria-mock-store.json"

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "did", "do", "does",
    "for", "from", "had", "has", "have", "how", "i", "in", "is", "it", "me",
    "my", "of", "on", "or", "so", "the", "to", "we", "what", "when", "who",
    "why", "with", "you", "your", "should", "can", "will",
}


def _tokens(text: str) -> set[str]:
    return {
        tok
        for tok in re.split(r"[^a-z0-9]+", text.lower())
        if tok and tok not in _STOPWORDS and len(tok) > 2
    }


def _stem(token: str) -> str:
    """Crude suffix stripping so 'promised'/'promise' and 'metrics'/'metric' match."""
    for suffix in ("ies", "ing", "ied", "ed", "es", "s"):
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[: -len(suffix)]
    return token


class LocalMemoryStore:
    """File-backed memory with Memoria's interface; shared across processes."""

    _lock = threading.Lock()

    def __init__(self, project: str = "default", path: str | Path | None = None, empty: bool = False):
        self.project = project
        self.path = Path(path or os.environ.get("MEMORIA_MOCK_STORE", DEFAULT_STORE))
        self.empty = empty

    # -- persistence ----------------------------------------------------------

    def _read(self) -> list[dict]:
        if self.empty or not self.path.exists():
            return []
        try:
            return json.loads(self.path.read_text())
        except (json.JSONDecodeError, OSError):
            return []

    def _write(self, rows: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(rows, indent=2, sort_keys=True))

    # -- MemoriaMemory-compatible interface ------------------------------------

    def save_sync(
        self,
        note: str,
        reason: str,
        topic: str,
        confidence: str = "high",
        source: str | None = None,
    ) -> dict:
        with LocalMemoryStore._lock:
            rows = self._read()
            memory_id = f"mock-{len(rows) + 1:04d}"
            rows.append(
                {
                    "memory_id": memory_id,
                    "note": note,
                    "reason": reason,
                    "topic": topic,
                    "confidence": confidence,
                    "project": self.project,
                    "source": source,
                    "verification": "local-mock (unsigned)",
                }
            )
            self._write(rows)
        return {"memory_id": memory_id, "mock": True}

    def recall_sync(self, query: str, limit: int = 5) -> list[dict]:
        rows = [r for r in self._read() if r.get("project") == self.project]
        query_terms = {_stem(t) for t in _tokens(query)}
        if not query_terms:
            return []
        scored = []
        for row in rows:
            row_terms = {_stem(t) for t in _tokens(f"{row['note']} {row.get('reason', '')} {row.get('topic', '')}")}
            overlap = len(query_terms & row_terms)
            if overlap:
                scored.append((overlap / len(query_terms), row))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [row for _, row in scored[:limit]]

    def receipt_sync(self, memory_id: str) -> dict:
        for row in self._read():
            if row["memory_id"] == memory_id:
                payload = json.dumps(
                    {"note": row["note"], "reason": row["reason"], "topic": row["topic"]},
                    sort_keys=True,
                )
                return {
                    "mock": True,
                    "memory_id": memory_id,
                    "content_sha256": hashlib.sha256(payload.encode()).hexdigest(),
                    "signature": "mock — unsigned; local preview only, not evidence",
                    "warning": "local-mock receipt: NOT cryptographic evidence",
                }
        return {"mock": True, "error": f"no such memory {memory_id}"}

    def tools(self) -> list:
        """Same StructuredTool interface as MemoriaMemory.tools()."""
        from langchain_core.tools import StructuredTool

        def save(note: str, reason: str, topic: str, confidence: str = "high") -> str:
            return json.dumps(self.save_sync(note, reason, topic, confidence=confidence))

        def recall(query: str, limit: int = 5) -> str:
            return json.dumps(self.recall_sync(query, limit=limit))

        def receipt(memory_id: str) -> str:
            return json.dumps(self.receipt_sync(memory_id))

        return [
            StructuredTool.from_function(func=save, name="memoria_save", description="Save a memory (local mock backend)"),
            StructuredTool.from_function(func=recall, name="memoria_recall", description="Recall memories (local mock backend)"),
            StructuredTool.from_function(func=receipt, name="memoria_receipt", description="Fetch a receipt (local mock backend)"),
        ]


def open_memory(project: str, backend: str | None = None) -> Any:
    """Factory — pick the memory backend from MEMORIA_BACKEND (default: live).

    live   real Memoria account; needs MEMORIA_API_KEY (the evidence path)
    mock   local file-backed store shared across processes (no key needed)
    empty  always-empty store; the no-memory arm of the A/B measurement
    """
    backend = (backend or os.environ.get("MEMORIA_BACKEND", "live")).strip().lower()
    if backend == "live":
        from .memoria_langchain import MemoriaMemory

        return MemoriaMemory(project=project)
    if backend == "mock":
        return LocalMemoryStore(project=project)
    if backend == "empty":
        return LocalMemoryStore(project=project, empty=True)
    raise ValueError(f"unknown MEMORIA_BACKEND {backend!r} — use live|mock|empty")
