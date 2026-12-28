"""Data the desk stores, passes to the model, and returns."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, computed_field

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class Category(StrEnum):
    UMBRELLA = "umbrella"
    BAG = "bag"
    CLOTHING = "clothing"
    ELECTRONICS = "electronics"
    KEYS = "keys"
    WALLET = "wallet"
    BOOK = "book"
    TOY = "toy"
    OTHER = "other"


class ItemStatus(StrEnum):
    HELD = "held"
    RESERVED = "reserved"
    RETURNED = "returned"


class ReportStatus(StrEnum):
    NEEDS_INFO = "needs_info"
    OPEN = "open"
    REVIEW = "review"
    AWAITING_PROOF = "awaiting_proof"
    RETURNED = "returned"


class ReadFacts(BaseModel):
    """What the model reads out of one message. Nothing here is trusted until it is checked.

    The fields are explained in the prompt, not here: some OpenAI-compatible servers use the
    schema only to constrain the output and never show its descriptions to the model.
    """

    category: Category | None
    colors: list[str]
    brand: str | None
    station: str | None
    when: str | None
    keywords: list[str]


class Facts(BaseModel):
    """Checked facts about the lost item."""

    category: Category | None = None
    colors: list[str] = []
    brand: str | None = None
    station: str | None = None
    lost_on: date | None = None
    keywords: list[str] = []


class FoundItemCreate(BaseModel):
    category: Category
    colors: list[ShortText] = Field(default=[], max_length=4)
    brand: ShortText | None = None
    station: ShortText
    found_on: date | None = Field(default=None, description="Defaults to today")
    description: Text
    proof_question: ShortText = Field(description="Something only the owner can answer")
    proof_answer: ShortText = Field(description="Never sent to the model or the rider")


class FoundItem(BaseModel):
    id: int
    category: Category
    colors: list[str]
    brand: str | None
    station: str
    found_on: date
    description: str
    proof_question: str
    proof_answer: str
    status: ItemStatus = ItemStatus.HELD


class Match(BaseModel):
    item_id: int
    score: int
    reasons: list[str]


class Message(BaseModel):
    text: str
    sent_on: date


class Report(BaseModel):
    id: int
    contact_name: str
    messages: list[Message]
    created_on: date
    status: ReportStatus = ReportStatus.OPEN
    facts: Facts | None = None
    question: str | None = None
    match: Match | None = None
    draft: str | None = None
    draft_source: Literal["model", "template"] | None = None
    reply: str | None = None
    excluded: list[int] = []
    notes: list[str] = []

    @computed_field
    @property
    def reference(self) -> str:
        return f"SG-{self.id:04d}"


class ReportView(Report):
    item: FoundItem | None = None


class ReportCreate(BaseModel):
    contact_name: ShortText
    text: Text


class ReplyCreate(BaseModel):
    text: Text


class ReviewDecision(BaseModel):
    decision: Literal["approve", "reject"]
    text: Text | None = Field(default=None, description="Edited reply to send instead of the draft")


class HandoverResult(BaseModel):
    proof_ok: bool


class OpenReportMatch(BaseModel):
    reference: str
    report_id: int
    score: int


class FoundItemCreated(BaseModel):
    item: FoundItem
    open_reports: list[OpenReportMatch] = Field(
        description="Open reports this item could belong to; rematch them to draft a reply"
    )
