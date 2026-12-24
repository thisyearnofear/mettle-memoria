"""Cross-tool memory proof — the strongest portability evidence.

    python -m mettle_memoria.cross_tool [--evidence evidence]

Memories in this repo's demo are saved by OUR integration: a Python client
over Memoria's streamable-HTTP MCP endpoint, wired into a LangGraph agent.

This module recalls them through a completely independent implementation:
the official `memoria-agent` npm CLI's stdio MCP server — TypeScript, a
different MCP transport (stdio vs streamable-HTTP), a different client
runtime, exactly as Claude Code/Cursor/Desktop consume it. If a memory
written by our LangGraph integration is retrievable — signature intact —
through the official TypeScript client, memory is genuinely portable across
tools, not just across processes of one client.

Requires: `npx memoria-agent` (Node 18+) and MEMORIA_API_KEY. Read-only —
this script never saves, so it cannot burn write actions. Skips cleanly
(with a non-zero exit and a reason on stderr) when either is missing.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

QUERY = "leveling rubric Dana commitment"


def _parse_blocks(result: Any) -> list[dict]:
    out = []
    for block in getattr(result, "content", []) or []:
        text = getattr(block, "text", None)
        if text is None:
            continue
        try:
            parsed = json.loads(text)
            out.append(parsed if isinstance(parsed, dict) else {"raw": text})
        except json.JSONDecodeError:
            out.append({"raw": text})
    return out


async def recall_via_stdio(query: str, limit: int = 10) -> dict:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = dict(os.environ)
    server = StdioServerParameters(
        command="npx", args=["-y", "memoria-agent", "mcp"], env=env,
    )
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            tool_names = [t.name for t in tools.tools]
            if "find_memory" not in tool_names:
                raise RuntimeError(f"find_memory not exposed by stdio server; got {tool_names}")
            result = await session.call_tool("find_memory", {"query": query, "limit": limit})
            if getattr(result, "isError", False):
                raise RuntimeError(f"find_memory failed: {result}")
            return {
                "tool_names": tool_names,
                "memories": _parse_blocks(result),
            }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", default="evidence", help="evidence directory")
    parser.add_argument("--query", default=QUERY, help="recall query")
    args = parser.parse_args()

    if not shutil.which("npx"):
        print("cross-tool check skipped: npx not on PATH", file=sys.stderr)
        return 1
    if not os.environ.get("MEMORIA_API_KEY"):
        # mirror the .env loading the main client does
        try:
            from dotenv import load_dotenv

            load_dotenv()
        except ImportError:
            pass
    if not os.environ.get("MEMORIA_API_KEY"):
        print("cross-tool check skipped: MEMORIA_API_KEY not set", file=sys.stderr)
        return 1

    print("[cross-tool] recalling through the official TypeScript stdio MCP server")
    print(f"[cross-tool] (independent implementation — not this repo's Python client)")
    try:
        out = asyncio.run(recall_via_stdio(args.query))
    except Exception as exc:
        print(f"cross-tool recall failed: {exc}", file=sys.stderr)
        return 1

    raw_blocks = out["memories"]
    memories = [m for m in raw_blocks if isinstance(m, dict) and m.get("note")]
    verified = [m for m in memories if str(m.get("verification", "")).lower() == "verified"]
    print(f"[cross-tool] stdio server exposes {len(out['tool_names'])} tools; "
          f"recalled {len(memories)} memories, {len(verified)} signature-verified")
    for m in memories[:5]:
        print(f"  - [{m.get('verification', '?')}] {m['note'][:90]}")

    evidence = Path(args.evidence)
    evidence.mkdir(parents=True, exist_ok=True)
    record = {
        "proof": "memory written by this repo's Python/streamable-HTTP LangGraph integration, "
                 "recalled through the official memoria-agent TypeScript/stdio MCP server",
        "query": args.query,
        "transport": "stdio (typescript) — contrast: streamable-http (python) on the write path",
        "recalled_count": len(memories),
        "verified_count": len(verified),
        "memories": memories,
        "raw_blocks": raw_blocks,
        "note": "verified behavior at zero balance: the stdio proxy returns the "
                "insufficient-balance error as a plain text content block rather "
                "than a tool error, so JSON-parsing clients see an EMPTY memory "
                "set where this repo's Python client raises — integrators should "
                "treat empty recall as a soft failure, not ground truth",
    }
    path = evidence / "cross-tool-recall.json"
    path.write_text(json.dumps(record, indent=2, sort_keys=True))
    print(f"[cross-tool] evidence written to {path}")

    if not memories:
        print("[cross-tool] WARNING: no memories matched — run the debrief first", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
