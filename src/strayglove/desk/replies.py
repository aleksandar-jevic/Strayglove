"""What a reply may say: the brief for the model, the guard on its draft, and a plain template."""

from __future__ import annotations

import re
from dataclasses import dataclass

from strayglove.desk.vocabulary import colors_in, words
from strayglove.models import Facts, FoundItem

OFFICE = "Lost Property Office, 4 Depot Lane (Monday to Saturday, 08:00 to 18:00)"
MAX_WORDS = 120

_CLAIMS_CERTAINTY = re.compile(
    r"\b(we(?:'ve| have)? found your|we have your|is (?:definitely|certainly) yours|"
    r"your \w+ (?:has been|was) found)\b",
    re.IGNORECASE,
)
_CONTACT_DETAILS = re.compile(r"https?://|www\.|\S+@\S+|(?:\d[ ()-]*){9,}")


@dataclass(frozen=True)
class ReplyBrief:
    """Everything the model gets to write a reply from.

    It holds the rider's own words back to them and the question to ask. Details only the
    desk knows are left out, so the model can't give them away.
    """

    reference: str
    contact_name: str
    reported: str
    proof_question: str
    office: str = OFFICE


def make_brief(reference: str, contact_name: str, facts: Facts, item: FoundItem) -> ReplyBrief:
    parts = [*facts.colors, facts.brand or "", facts.category or "item"]
    return ReplyBrief(
        reference=reference,
        contact_name=contact_name,
        reported=" ".join(p for p in parts if p),
        proof_question=item.proof_question,
    )


def reply_issues(reply: str, brief: ReplyBrief, facts: Facts, item: FoundItem) -> list[str]:
    """Why a reply can't go out. The wording is fed back to the model for its next try."""
    issues: list[str] = []
    flat = " ".join(reply.split())
    question = " ".join(item.proof_question.split())

    if brief.reference not in flat:
        issues.append(f"Include the reference {brief.reference}.")
    if question.casefold() not in flat.casefold():
        issues.append(f'Include this question, unchanged: "{question}"')
    if (count := len(flat.split())) > MAX_WORDS:
        issues.append(f"Shorten it to {MAX_WORDS} words or fewer; it has {count}.")
    if _CLAIMS_CERTAINTY.search(flat.replace("’", "'")):
        issues.append("Say the item may be theirs; it isn't confirmed yet.")
    if _CONTACT_DETAILS.search(flat):
        issues.append("Leave out links, email addresses and phone numbers.")

    # The question is meant to be seen, and a rider called Brown isn't a colour.
    rest = flat
    for allowed in (question, brief.contact_name):
        rest = re.sub(re.escape(allowed), " ", rest, flags=re.IGNORECASE)
    if leaked := _leaks(rest, facts, item):
        issues.append(f"Remove details the rider didn't mention: {', '.join(leaked)}.")
    return issues


def _leaks(text: str, facts: Facts, item: FoundItem) -> list[str]:
    said = f" {' '.join(words(text))} "
    leaked = [c for c in colors_in(text) if c in item.colors and c not in facts.colors]
    if item.brand and item.brand.casefold() != (facts.brand or "").casefold():
        if f" {' '.join(words(item.brand))} " in said:
            leaked.append(item.brand)
    if item.station != facts.station and f" {item.station.casefold()} " in said:
        leaked.append(item.station)
    if f" {' '.join(words(item.proof_answer))} " in said:
        leaked.append("the answer to the question")
    return leaked


def template_reply(brief: ReplyBrief) -> str:
    """Used when the model's drafts keep failing the guard, or there is no model."""
    return (
        f"Dear {brief.contact_name},\n\n"
        f"Thank you for your report {brief.reference}. An item handed in to us may match the "
        f"{brief.reported} you described. To check that it is yours, please reply with the "
        f"answer to this question: {brief.proof_question}\n\n"
        f"Once we have confirmed it, you can collect it from the {brief.office}.\n\n"
        "Lost Property Desk"
    )
