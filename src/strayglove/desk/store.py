"""Found items and reports in SQLite, one JSON document per row."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from strayglove.errors import ConflictError, NotFoundError
from strayglove.models import Category, FoundItem, ItemStatus, Report, ReportStatus

_SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT, status TEXT NOT NULL, body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT, status TEXT NOT NULL, body TEXT NOT NULL
);
"""


class Store:
    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.executescript(_SCHEMA)
        self._lock = threading.RLock()

    def close(self) -> None:
        self._db.close()

    def _run(self, sql: str, *args: object) -> tuple[list[tuple], sqlite3.Cursor]:
        with self._lock:
            cursor = self._db.execute(sql, args)
            return cursor.fetchall(), cursor

    def _insert(self, table: str, status: str) -> int:
        _, cursor = self._run(f"INSERT INTO {table} (status, body) VALUES (?, '')", status)
        return cursor.lastrowid

    # ---- items ------------------------------------------------------------

    def add_item(self, **fields: object) -> FoundItem:
        with self._lock:
            item = FoundItem(id=self._insert("items", ItemStatus.HELD), **fields)
            self._run("UPDATE items SET body = ? WHERE id = ?", item.model_dump_json(), item.id)
        return item

    def get_item(self, item_id: int) -> FoundItem:
        rows, _ = self._run("SELECT status, body FROM items WHERE id = ?", item_id)
        if not rows:
            raise NotFoundError(f"No found item {item_id}")
        return _item(rows[0])

    def list_items(
        self, status: ItemStatus | None = None, category: Category | None = None
    ) -> list[FoundItem]:
        rows, _ = self._run("SELECT status, body FROM items ORDER BY id")
        return [
            item
            for item in map(_item, rows)
            if (status is None or item.status is status)
            and (category is None or item.category is category)
        ]

    def move_item(self, item_id: int, before: ItemStatus, after: ItemStatus) -> None:
        """Change an item's status, but only from the status the caller expects.

        One UPDATE, so two reports can't both reserve the same item.
        """
        _, cursor = self._run(
            "UPDATE items SET status = ? WHERE id = ? AND status = ?", after, item_id, before
        )
        if cursor.rowcount == 0:
            status = self.get_item(item_id).status
            raise ConflictError(f"Item {item_id} is {status}, not {before}")

    # ---- reports ----------------------------------------------------------

    def add_report(self, **fields: object) -> Report:
        with self._lock:
            report = Report(id=self._insert("reports", ReportStatus.OPEN), **fields)
            self.save_report(report)
        return report

    def save_report(self, report: Report) -> None:
        self._run(
            "UPDATE reports SET status = ?, body = ? WHERE id = ?",
            report.status,
            report.model_dump_json(),
            report.id,
        )

    def get_report(self, report_id: int) -> Report:
        rows, _ = self._run("SELECT body FROM reports WHERE id = ?", report_id)
        if not rows:
            raise NotFoundError(f"No report {report_id}")
        return Report.model_validate_json(rows[0][0])

    def list_reports(self, status: ReportStatus | None = None) -> list[Report]:
        rows, _ = self._run(
            "SELECT body FROM reports WHERE body != '' AND (?1 IS NULL OR status = ?1) ORDER BY id",
            status,
        )
        return [Report.model_validate_json(body) for (body,) in rows]

    def delete_report(self, report_id: int) -> None:
        self._run("DELETE FROM reports WHERE id = ?", report_id)


def _item(row: tuple[str, str]) -> FoundItem:
    status, body = row
    return FoundItem.model_validate_json(body).model_copy(update={"status": ItemStatus(status)})
