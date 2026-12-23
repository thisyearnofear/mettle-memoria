"""Async client for Memoria's hosted MCP memory service.

Wraps the official `mcp` Python client's streamable-HTTP transport. Each
account key identifies one agent; `save_memory` returns a signed receipt and
`get_receipt` returns it again with the Merkle proof and on-chain transaction
once the memory's hourly batch is anchored.

Environment:
    MEMORIA_URL      e.g. https://www.memoriaagent.site  (no trailing slash)
    MEMORIA_API_KEY  mem_... bearer key for one agent
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

DEFAULT_URL = "https://www.memoriaagent.site"


@dataclass
class MemoriaConfig:
    url: str
    api_key: str

    @classmethod
    def from_env(cls) -> "MemoriaConfig":
        try:
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:
            pass
        url = os.environ.get("MEMORIA_URL", DEFAULT_URL).rstrip("/")
        key = os.environ.get("MEMORIA_API_KEY", "").strip()
        if not key:
            raise RuntimeError(
                "MEMORIA_API_KEY is not set. Sign up at memoriaagent.site for an "
                "agent key, or use a read-only public demo key for read paths."
            )
        return cls(url=url, api_key=key)


def _text(result: Any) -> str:
    """Flatten an MCP CallToolResult into plain text."""
    parts = []
    for block in getattr(result, "content", []) or []:
        parts.append(getattr(block, "text", None) or str(block))
    return "\n".join(parts)


def _json(result: Any) -> Any:
    """Parse tool-result content blocks.

    Memoria returns one JSON text block per memory (or per receipt part), so a
    single block parses to a dict and several blocks parse to a list of dicts.
    Non-JSON text is returned under ``raw``. Error strings the server sends as
    ordinary text are re-raised as exceptions.
    """
    parsed: list[Any] = []
    for block in getattr(result, "content", []) or []:
        text = getattr(block, "text", None)
        if text is None:
            continue
        if text.startswith("Error executing tool"):
            raise RuntimeError(text)
        try:
            parsed.append(json.loads(text))
        except json.JSONDecodeError:
            parsed.append({"raw": text})
    if not parsed:
        return {"raw": ""}
    return parsed[0] if len(parsed) == 1 else parsed


class MemoriaClient:
    """One MCP session to Memoria for one agent key."""

    def __init__(self, config: MemoriaConfig | None = None):
        self.config = config or MemoriaConfig.from_env()
        self._http = None
        self._transport = None
        self._session: ClientSession | None = None

    async def __aenter__(self) -> "MemoriaClient":
        auth = {"Authorization": f"Bearer {self.config.api_key}"}
        self._http = httpx2.AsyncClient(
            headers=auth, timeout=httpx2.Timeout(30, read=300)
        )
        self._transport = streamable_http_client(
            f"{self.config.url}/mcp", http_client=self._http
        )
        read, write, *_ = await self._transport.__aenter__()
        self._session = ClientSession(read, write)
        await self._session.__aenter__()
        await self._session.initialize()
        return self

    async def __aexit__(self, *exc) -> None:
        if self._session is not None:
            await self._session.__aexit__(*exc)
        if self._transport is not None:
            await self._transport.__aexit__(*exc)
        if self._http is not None:
            await self._http.aclose()

    async def call(self, tool: str, arguments: dict[str, Any]) -> Any:
        if self._session is None:
            raise RuntimeError("use `async with MemoriaClient()`")
        result = await self._session.call_tool(tool, arguments)
        if getattr(result, "isError", False):
            raise RuntimeError(f"{tool} failed: {_text(result)}")
        return _json(result)

    async def save_memory(
        self,
        note: str,
        reason: str,
        topic: str,
        *,
        confidence: str = "high",
        project: str | None = None,
        source: str | None = None,
    ) -> dict:
        args: dict[str, Any] = {
            "note": note,
            "reason": reason,
            "topic": topic,
            "confidence": confidence,
        }
        if project:
            args["project"] = project
        if source:
            args["source"] = source
        return await self.call("save_memory", args)

    async def find_memory(self, query: str, *, limit: int = 5) -> dict:
        return await self.call("find_memory", {"query": query, "limit": limit})

    async def list_memories(self, *, topic: str | None = None, limit: int = 20) -> dict:
        args: dict[str, Any] = {"limit": limit}
        if topic:
            args["topic"] = topic
        return await self.call("list_memories", args)

    async def get_receipt(self, memory_id: str) -> dict:
        return await self.call("get_receipt", {"memory_id": memory_id})
