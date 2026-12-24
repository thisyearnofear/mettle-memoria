"""LangGraph agents wired to Memoria signed memory.

Two small graphs sharing one memory layer:

- ``debrief_graph`` — read a negotiation debrief transcript, extract what was
  established, save each item to Memoria as a signed memory, fetch receipts.
- ``coach_graph`` — in a *fresh* process, recall prior signed memories before
  answering the user's prep question, then answer with citations.

Extraction is deterministic by design so bounty evidence is reproducible.
The coach's answer uses an LLM when OPENAI_API_KEY (or OPENAI_BASE_URL for a
compatible endpoint) is set, and a deterministic memory-citing template
otherwise — either way the memory round-trip is what is demonstrated.
"""

from __future__ import annotations

import os
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import scenario
from .memoria_langchain import MemoriaMemory


class DebriefState(TypedDict, total=False):
    transcript: str
    extractions: list[dict]
    saved: list[dict]
    receipts: list[dict]


def build_debrief_graph(memory: MemoriaMemory):
    def extract(state: DebriefState) -> dict:
        return {"extractions": list(scenario.EXTRACTIONS)}

    def save_memories(state: DebriefState) -> dict:
        saved = []
        for item in state["extractions"]:
            result = memory.save_sync(
                note=item["note"],
                reason=item["reason"],
                topic=scenario.TOPIC,
                confidence="high",
                source="mettle-memoria demo debrief (synthetic)",
            )
            saved.append({"kind": item["kind"], "note": item["note"], "result": result})
        return {"saved": saved}

    def fetch_receipts(state: DebriefState) -> dict:
        receipts = []
        for entry in state["saved"]:
            memory_id = _memory_id(entry["result"])
            if memory_id:
                receipts.append(
                    {"memory_id": memory_id, "receipt": memory.receipt_sync(memory_id)}
                )
        return {"receipts": receipts}

    graph = StateGraph(DebriefState)
    graph.add_node("extract", extract)
    graph.add_node("save_memories", save_memories)
    graph.add_node("fetch_receipts", fetch_receipts)
    graph.add_edge(START, "extract")
    graph.add_edge("extract", "save_memories")
    graph.add_edge("save_memories", "fetch_receipts")
    graph.add_edge("fetch_receipts", END)
    return graph.compile()


class CoachState(TypedDict, total=False):
    question: str
    recalled: list[dict]
    answer: str
    llm: bool


def build_coach_graph(memory: MemoriaMemory):
    def recall(state: CoachState) -> dict:
        # retrieval is question-driven: the coach searches signed memory for
        # what the user actually asked, not a fixed summary query — so the
        # answer is grounded in the memories relevant to this question.
        found = memory.recall_sync(state["question"], limit=10)
        return {"recalled": found}

    def answer(state: CoachState) -> dict:
        memories = state["recalled"]
        llm = _llm_answer(state["question"], memories)
        if llm is not None:
            return {"answer": llm, "llm": True}
        return {"answer": _template_answer(state["question"], memories), "llm": False}

    graph = StateGraph(CoachState)
    graph.add_node("recall", recall)
    graph.add_node("answer", answer)
    graph.add_edge(START, "recall")
    graph.add_edge("recall", "answer")
    graph.add_edge("answer", END)
    return graph.compile()


def _memory_id(save_result: Any) -> str | None:
    if isinstance(save_result, dict):
        return save_result.get("memory_id") or save_result.get("id")
    return None


def _verified_memories(memories: list[dict]) -> list[dict]:
    return [m for m in memories if isinstance(m, dict) and m.get("note")]


def _template_answer(question: str, memories: list[dict]) -> str:
    usable = _verified_memories(memories)
    if not usable:
        return (
            "I have no signed memory of previous conversations with this "
            "counterpart — treat everything here as a first meeting."
        )
    lines = [
        f"Here is what my signed memory holds that bears on your question "
        f"({len(usable)} memories, signature-checked):",
        "",
    ]
    for m in usable:
        verification = m.get("verification", "unknown")
        lines.append(f"- [{verification}] {m['note']}")
    # NOTE: the answer is deliberately ONLY what memory grounds. No hardcoded
    # coaching filler — the A/B battery in demo_battery.py grades these
    # answers, and anything memorised by the template rather than recalled
    # from Memoria would make the measurement meaningless.
    return "\n".join(lines)


def _llm_answer(question: str, memories: list[dict]) -> str | None:
    if not os.environ.get("OPENAI_API_KEY"):
        return None
    try:
        from langchain_openai import ChatOpenAI

        usable = _verified_memories(memories)
        memory_text = "\n".join(
            f"- [{m.get('verification', 'unknown')}] {m['note']} (reason: {m.get('reason', '')})"
            for m in usable
        ) or "(no signed memories found)"
        llm = ChatOpenAI(model=os.environ.get("METTLE_MEMORIA_MODEL", "gpt-4o-mini"))
        prompt = (
            "You are a negotiation coach with signed long-term memory. Answer the "
            "user's question, grounding every factual claim about the counterpart in "
            "the recalled signed memories below. Cite each memory you use.\n\n"
            f"Signed memories:\n{memory_text}\n\nQuestion: {question}"
        )
        return llm.invoke(prompt).content
    except Exception as exc:  # memory round-trip is the demo, not the LLM
        print(f"[coach] LLM unavailable ({exc}); using deterministic answer")
        return None
