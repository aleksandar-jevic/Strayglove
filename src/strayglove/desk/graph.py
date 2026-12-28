"""The workflow for one report, as a LangGraph state graph.

    read ─► check ─┬─► (ask the rider)
                   └─► match ─┬─► (stay open)
                       ▲      └─► draft ─► guard ─► review ─► (send)
                       │            ▲        │        │
                       │            └─ fix ──┘        │
                       └──────── not this item ───────┘

The model works only in `read` and `draft`. `review` interrupts the run until a member of
staff decides; the checkpointer keeps it paused, even across a restart.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any, Literal, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from strayglove.desk.assistant import Assistant
from strayglove.desk.facts import check_facts, missing_question
from strayglove.desk.matching import best_match
from strayglove.desk.replies import make_brief, reply_issues, template_reply
from strayglove.errors import AssistantError
from strayglove.models import Facts, FoundItem, ReadFacts

MAX_DRAFTS = 3


class DeskState(TypedDict, total=False):
    """Plain JSON values only, so checkpoints stay readable and portable."""

    entry: Literal["read", "match"]
    reference: str
    contact_name: str
    message: str
    sent_on: str
    read: dict[str, Any]
    facts: dict[str, Any] | None
    question: str | None
    excluded: list[int]
    match: dict[str, Any] | None
    draft: str | None
    draft_source: Literal["model", "template"] | None
    drafts: int
    issues: list[str]
    reply: str | None
    notes: list[str]


def build_graph(
    assistant: Assistant,
    held_items: Callable[[], list[FoundItem]],
    get_item: Callable[[int], FoundItem],
    checkpointer: BaseCheckpointSaver,
) -> CompiledStateGraph:
    def noted(state: DeskState, *notes: str) -> list[str]:
        return [*state.get("notes", []), *notes]

    def context(state: DeskState):
        facts = Facts.model_validate(state["facts"])
        item = get_item(state["match"]["item_id"])
        return make_brief(state["reference"], state["contact_name"], facts, item), facts, item

    def read(state: DeskState) -> DeskState:
        facts = assistant.read_message(state["message"], state.get("question"))
        return {"read": facts.model_dump(mode="json")}

    def check(state: DeskState) -> DeskState:
        known = state.get("facts")
        facts, notes = check_facts(
            ReadFacts.model_validate(state["read"]),
            state["message"],
            date.fromisoformat(state["sent_on"]),
            Facts.model_validate(known) if known else None,
        )
        return {
            "facts": facts.model_dump(mode="json"),
            "question": missing_question(facts),
            "notes": noted(state, *notes),
        }

    def match(state: DeskState) -> DeskState:
        facts = Facts.model_validate(state["facts"])
        found = best_match(facts, held_items(), state.get("excluded", []))
        return {
            "match": found.model_dump(mode="json") if found else None,
            "draft": None,
            "draft_source": None,
            "drafts": 0,
            "issues": [],
            "reply": None,
        }

    def draft(state: DeskState) -> DeskState:
        brief, _, _ = context(state)
        attempt = state["drafts"] + 1
        try:
            text = assistant.draft_reply(brief, state.get("draft"), state["issues"])
        except AssistantError as exc:
            # The match is still good; don't lose it because the model is down.
            return {
                "draft": template_reply(brief),
                "draft_source": "template",
                "drafts": MAX_DRAFTS,
                "notes": noted(state, f"Used the standard reply. {exc.message}"),
            }
        source = "template" if assistant.name == "offline" else "model"
        return {"draft": text, "draft_source": source, "drafts": attempt}

    def guard(state: DeskState) -> DeskState:
        brief, facts, item = context(state)
        issues = reply_issues(state["draft"], brief, facts, item)
        if not issues or state["draft_source"] == "template":
            return {"issues": []}
        note = f"Draft {state['drafts']} held back: {' '.join(issues)}"
        if state["drafts"] < MAX_DRAFTS:
            return {"issues": issues, "notes": noted(state, note)}
        return {
            "issues": [],
            "draft": template_reply(brief),
            "draft_source": "template",
            "notes": noted(state, note, "Used the standard reply instead."),
        }

    def review(state: DeskState) -> DeskState:
        decision = interrupt({"match": state["match"], "draft": state["draft"]})
        if decision["decision"] == "approve":
            return {"reply": decision.get("text") or state["draft"]}
        item_id = state["match"]["item_id"]
        return {
            "excluded": [*state.get("excluded", []), item_id],
            "notes": noted(state, f"Staff ruled out item {item_id}"),
        }

    graph = StateGraph(DeskState)
    for node in (read, check, match, draft, guard, review):
        graph.add_node(node.__name__, node)

    graph.add_conditional_edges(START, lambda s: s["entry"], ["read", "match"])
    graph.add_edge("read", "check")
    graph.add_conditional_edges(
        "check", lambda s: END if s["question"] else "match", ["match", END]
    )
    graph.add_conditional_edges("match", lambda s: "draft" if s["match"] else END, ["draft", END])
    graph.add_edge("draft", "guard")
    graph.add_conditional_edges(
        "guard", lambda s: "draft" if s["issues"] else "review", ["draft", "review"]
    )
    graph.add_conditional_edges("review", lambda s: END if s["reply"] else "match", ["match", END])
    return graph.compile(checkpointer=checkpointer)
