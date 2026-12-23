"""Reusable LangChain/LangGraph integration for Memoria signed agent memory.

This module is the framework-starter piece: it wraps Memoria's MCP tools as
langchain-core StructuredTools plus one synchronous facade, so any LangGraph
agent can save and recall signed memories with three lines of wiring:

    memory = MemoriaMemory()
    tools = memory.tools()          # pass to a LangGraph ToolNode / agent
    recalled = memory.recall_sync("What did Dana commit to?")

Concurrency design: the MCP streamable-HTTP client is anyio-based and its
cancel scopes must be entered and exited inside one task. The facade
therefore runs a single background event-loop thread with one worker task
that owns the client for the process lifetime; sync calls submit operations
to that worker through a queue. This is also the efficient shape — one MCP
session is reused across every save/recall instead of reconnecting per call.
"""

from __future__ import annotations

import asyncio
import atexit
import concurrent.futures
import json
import threading
from typing import Any

from langchain_core.tools import StructuredTool

from .memoria_client import MemoriaClient, MemoriaConfig

_STOP = object()


class _Worker:
    """One event-loop thread whose single worker task owns the MCP client."""

    def __init__(self, config: MemoriaConfig):
        self.config = config
        self.loop = asyncio.new_event_loop()
        self._inbox: asyncio.Queue = asyncio.Queue()
        self._ready = threading.Event()
        self._error: BaseException | None = None
        self.thread = threading.Thread(target=self._thread_main, daemon=True)
        self.thread.start()
        if not self._ready.wait(timeout=30):
            raise RuntimeError("Memoria worker failed to start within 30s")
        if self._error is not None:
            raise RuntimeError(f"Memoria worker failed to connect: {self._error}")

    def _thread_main(self) -> None:
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._run())
        finally:
            try:
                self.loop.run_until_complete(self.loop.shutdown_asyncgens())
            except Exception:
                pass

    async def _run(self) -> None:
        try:
            async with MemoriaClient(self.config) as client:
                self._ready.set()
                while True:
                    item = await self._inbox.get()
                    if item is _STOP:
                        return
                    tool, args, future = item
                    try:
                        future.set_result(await client.call(tool, args))
                    except BaseException as exc:
                        future.set_exception(exc)
        except BaseException as exc:
            self._error = exc
            self._ready.set()

    def submit(self, tool: str, args: dict) -> Any:
        """Call a Memoria tool from any synchronous context; blocks for the result.

        concurrent.futures.Future is thread-safe, so the worker task resolves
        it directly and the submitting thread just waits on it.
        """
        future: concurrent.futures.Future = concurrent.futures.Future()
        asyncio.run_coroutine_threadsafe(self._put((tool, args, future)), self.loop)
        return future.result(timeout=120)

    async def _put(self, item) -> None:
        await self._inbox.put(item)

    def stop(self) -> None:
        try:
            asyncio.run_coroutine_threadsafe(self._put(_STOP), self.loop)
        except Exception:
            pass
        self.thread.join(timeout=10)
        if not self.loop.is_closed():
            try:
                self.loop.close()
            except Exception:
                pass


class MemoriaMemory:
    """Sync facade over the async Memoria MCP client — the copy-paste starter."""

    _worker: _Worker | None = None
    _worker_lock = threading.Lock()

    def __init__(self, config: MemoriaConfig | None = None, project: str = "default"):
        self.config = config or MemoriaConfig.from_env()
        self.project = project
        with MemoriaMemory._worker_lock:
            if MemoriaMemory._worker is None:
                MemoriaMemory._worker = _Worker(self.config)
                atexit.register(self._shutdown)

    @staticmethod
    def _shutdown() -> None:
        if MemoriaMemory._worker is not None:
            MemoriaMemory._worker.stop()
            MemoriaMemory._worker = None

    def _call(self, tool: str, args: dict) -> Any:
        if MemoriaMemory._worker is None:
            raise RuntimeError("Memoria worker is shut down")
        return MemoriaMemory._worker.submit(tool, args)

    # -- direct memory operations --------------------------------------------

    def save_sync(
        self,
        note: str,
        reason: str,
        topic: str,
        confidence: str = "high",
        source: str | None = None,
    ) -> dict:
        args: dict[str, Any] = {
            "note": note,
            "reason": reason,
            "topic": topic,
            "confidence": confidence,
            "project": self.project,
        }
        if source:
            args["source"] = source
        return self._call("save_memory", args)

    def recall_sync(self, query: str, limit: int = 5) -> list[dict]:
        result = self._call("find_memory", {"query": query, "limit": limit})
        items = result if isinstance(result, list) else [result]
        # a query with no matches comes back as zero content blocks, which the
        # client surfaces as {"raw": ""} — that is "no memories", not one.
        return [m for m in items if isinstance(m, dict) and m.get("note")]

    def receipt_sync(self, memory_id: str) -> dict:
        return self._call("get_receipt", {"memory_id": memory_id})

    # -- LangChain tool interface --------------------------------------------

    def tools(self) -> list[StructuredTool]:
        """LangChain tools for use in any LangGraph ToolNode or react agent."""

        def save(note: str, reason: str, topic: str, confidence: str = "high") -> str:
            result = self.save_sync(note, reason, topic, confidence=confidence)
            return json.dumps(result)

        def recall(query: str, limit: int = 5) -> str:
            return json.dumps(self.recall_sync(query, limit=limit))

        def receipt(memory_id: str) -> str:
            return json.dumps(self.receipt_sync(memory_id))

        return [
            StructuredTool.from_function(
                func=save,
                name="memoria_save",
                description=(
                    "Save a signed long-term memory to Memoria: a note or decision, "
                    "the reason behind it, a topic path like 'counterparts/dana', and "
                    "confidence low/medium/high. Returns the memory id and receipt."
                ),
            ),
            StructuredTool.from_function(
                func=recall,
                name="memoria_recall",
                description=(
                    "Search signed long-term memories by question or keywords. "
                    "Returns the best matches with their signature verification status."
                ),
            ),
            StructuredTool.from_function(
                func=receipt,
                name="memoria_receipt",
                description=(
                    "Fetch a memory's receipt: signed content, Ed25519 signature, "
                    "Merkle proof and on-chain anchor once batched. Verifiable offline "
                    "with `memoria-agent receipt verify`."
                ),
            ),
        ]
