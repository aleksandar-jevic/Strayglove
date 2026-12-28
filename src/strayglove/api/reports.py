from fastapi import APIRouter, status

from strayglove.api.deps import DeskDep
from strayglove.models import (
    HandoverResult,
    ReplyCreate,
    ReportCreate,
    ReportStatus,
    ReportView,
    ReviewDecision,
)

router = APIRouter(prefix="/reports", tags=["lost reports"])


@router.get("")
def list_reports(desk: DeskDep, status: ReportStatus | None = None) -> list[ReportView]:
    return desk.list_reports(status)


@router.post("", status_code=status.HTTP_201_CREATED)
def submit_report(new: ReportCreate, desk: DeskDep) -> ReportView:
    """Read the report, look for a match, and draft a reply for staff to review."""
    return desk.submit(new)


@router.get("/{report_id}")
def get_report(report_id: int, desk: DeskDep) -> ReportView:
    return desk.get_report(report_id)


@router.post("/{report_id}/answer")
def answer_question(report_id: int, reply: ReplyCreate, desk: DeskDep) -> ReportView:
    """The rider's answer when the desk needed more information."""
    return desk.answer(report_id, reply.text)


@router.post("/{report_id}/review")
def review_draft(report_id: int, decision: ReviewDecision, desk: DeskDep) -> ReportView:
    """Approve the drafted reply (optionally edited), or reject the match and try the next."""
    return desk.review(report_id, decision)


@router.post("/{report_id}/handover")
def hand_over(report_id: int, result: HandoverResult, desk: DeskDep) -> ReportView:
    """Record whether the rider answered the proof question correctly."""
    return desk.handover(report_id, result.proof_ok)


@router.post("/{report_id}/rematch")
def rematch(report_id: int, desk: DeskDep) -> ReportView:
    """Search again for an open report, for example after a new item was handed in."""
    return desk.rematch(report_id)
