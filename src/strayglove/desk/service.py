"""The desk: runs the workflow for each report and keeps items and reports in step with it."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable
from datetime import date
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from strayglove.desk.assistant import Assistant
from strayglove.desk.graph import build_graph
from strayglove.desk.matching import MIN_SCORE, score_item
from strayglove.desk.replies import make_brief, reply_issues
from strayglove.desk.store import Store
from strayglove.desk.vocabulary import colors_in, find_station
from strayglove.errors import AppError, ConflictError
from strayglove.models import (
    Facts,
    FoundItem,
    FoundItemCreate,
    FoundItemCreated,
    ItemStatus,
    Match,
    Message,
    OpenReportMatch,
    Report,
    ReportCreate,
    ReportStatus,
    ReportView,
    ReviewDecision,
)


class Desk:
    def __init__(
        self,
        assistant: Assistant,
        data_dir: Path,
        today: Callable[[], date] = date.today,
    ) -> None:
        data_dir.mkdir(parents=True, exist_ok=True)
        self.assistant = assistant
        self.store = Store(data_dir / "desk.db")
        self._today = today
        self._checkpoints = sqlite3.connect(data_dir / "checkpoints.db", check_same_thread=False)
        self._saver = SqliteSaver(self._checkpoints)
        self._graph = build_graph(
            assistant,
            held_items=lambda: self.store.list_items(ItemStatus.HELD),
            get_item=self.store.get_item,
            checkpointer=self._saver,
        )
        self._locks: dict[int, threading.Lock] = {}

    def close(self) -> None:
        self._checkpoints.close()
        self.store.close()

    # ---- found items ------------------------------------------------------

    def add_item(self, new: FoundItemCreate) -> FoundItemCreated:
        station = find_station(new.station)
        if station is None:
            raise AppError(f"'{new.station}' isn't a station on this line")
        found_on = new.found_on or self._today()
        if found_on > self._today():
            raise AppError("found_on can't be in the future")
        for color in new.colors:
            if not colors_in(color):
                raise AppError(f"'{color}' isn't a colour the desk files items under")

        fields = new.model_dump() | {
            "station": station,
            "found_on": found_on,
            "colors": colors_in(" ".join(new.colors)),
        }
        item = self.store.add_item(**fields)

        waiting = [
            OpenReportMatch(reference=report.reference, report_id=report.id, score=match.score)
            for report in self.store.list_reports(ReportStatus.OPEN)
            if report.facts and (match := score_item(report.facts, item))
            if match.score >= MIN_SCORE
        ]
        waiting.sort(key=lambda m: (-m.score, m.report_id))
        return FoundItemCreated(item=item, open_reports=waiting)

    # ---- reports ----------------------------------------------------------

    def submit(self, new: ReportCreate) -> ReportView:
        today = self._today()
        report = self.store.add_report(
            contact_name=new.contact_name,
            messages=[Message(text=new.text, sent_on=today)],
            created_on=today,
        )
        with self._lock(report.id):
            try:
                return self._read(report, new.text)
            except Exception:
                # Nothing was filed, so the rider can simply send it again.
                self.store.delete_report(report.id)
                self._saver.delete_thread(report.reference)
                raise

    def answer(self, report_id: int, text: str) -> ReportView:
        """More from the rider, when the first message didn't say enough to search with."""
        with self._lock(report_id):
            report = self._expect(report_id, ReportStatus.NEEDS_INFO)
            report.messages.append(Message(text=text, sent_on=self._today()))
            return self._read(report, text)

    def rematch(self, report_id: int) -> ReportView:
        with self._lock(report_id):
            return self._match(self._expect(report_id, ReportStatus.OPEN))

    def review(self, report_id: int, decision: ReviewDecision) -> ReportView:
        with self._lock(report_id):
            report = self._expect(report_id, ReportStatus.REVIEW)
            if decision.decision == "reject":
                return self._run(report, Command(resume=decision.model_dump()))

            item = self.store.get_item(report.match.item_id)
            if decision.text:
                brief = make_brief(report.reference, report.contact_name, report.facts, item)
                if issues := reply_issues(decision.text, brief, report.facts, item):
                    raise AppError(f"This reply can't be sent. {' '.join(issues)}")

            self.store.move_item(item.id, ItemStatus.HELD, ItemStatus.RESERVED)
            try:
                return self._run(report, Command(resume=decision.model_dump()))
            except Exception:
                self.store.move_item(item.id, ItemStatus.RESERVED, ItemStatus.HELD)
                raise

    def handover(self, report_id: int, proof_ok: bool) -> ReportView:
        """Staff compared the rider's answer with the item."""
        with self._lock(report_id):
            report = self._expect(report_id, ReportStatus.AWAITING_PROOF)
            item_id = report.match.item_id
            if proof_ok:
                self.store.move_item(item_id, ItemStatus.RESERVED, ItemStatus.RETURNED)
                report.status = ReportStatus.RETURNED
                self.store.save_report(report)
                return self.view(report)

            self.store.move_item(item_id, ItemStatus.RESERVED, ItemStatus.HELD)
            report.excluded.append(item_id)
            report.notes.append(f"Wrong answer for item {item_id}; put it back on the shelf")
            return self._match(report)

    def get_report(self, report_id: int) -> ReportView:
        return self.view(self.store.get_report(report_id))

    def list_reports(self, status: ReportStatus | None = None) -> list[ReportView]:
        return [self.view(report) for report in self.store.list_reports(status)]

    def view(self, report: Report) -> ReportView:
        item: FoundItem | None = self.store.get_item(report.match.item_id) if report.match else None
        return ReportView(**report.model_dump(), item=item)

    # ---- running the workflow ----------------------------------------------

    def _lock(self, report_id: int) -> threading.Lock:
        """One request at a time per report; other reports carry on."""
        return self._locks.setdefault(report_id, threading.Lock())

    def _expect(self, report_id: int, status: ReportStatus) -> Report:
        report = self.store.get_report(report_id)
        if report.status is not status:
            raise ConflictError(f"{report.reference} is {report.status}, not {status}")
        return report

    def _read(self, report: Report, text: str) -> ReportView:
        start = {"entry": "read", "message": text, "sent_on": self._today().isoformat()}
        return self._run(report, self._inputs(report) | start)

    def _match(self, report: Report) -> ReportView:
        return self._run(report, self._inputs(report) | {"entry": "match"})

    @staticmethod
    def _inputs(report: Report) -> dict:
        return {
            "reference": report.reference,
            "contact_name": report.contact_name,
            "facts": report.facts.model_dump(mode="json") if report.facts else None,
            "question": report.question,
            "excluded": report.excluded,
            "notes": report.notes,
            "match": None,
        }

    def _run(self, report: Report, step: dict | Command) -> ReportView:
        config = {"configurable": {"thread_id": report.reference}}
        state = self._graph.invoke(step, config)

        report.facts = Facts.model_validate(state["facts"])
        report.question = state.get("question")
        report.match = Match.model_validate(state["match"]) if state.get("match") else None
        report.draft = state.get("draft")
        report.draft_source = state.get("draft_source")
        report.reply = state.get("reply")
        report.excluded = state.get("excluded", [])
        report.notes = state.get("notes", [])
        if state.get("__interrupt__"):
            report.status = ReportStatus.REVIEW
        elif report.reply:
            report.status = ReportStatus.AWAITING_PROOF
        elif report.question:
            report.status = ReportStatus.NEEDS_INFO
        else:
            report.status = ReportStatus.OPEN
        self.store.save_report(report)
        return self.view(report)
