"""Shared pytest fixtures. No API key or network needed."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from strayglove.config import Settings
from strayglove.desk.assistant import OfflineAssistant
from strayglove.desk.service import Desk
from strayglove.errors import AssistantError
from strayglove.main import create_app
from strayglove.seed import seed_demo

TODAY = date(2026, 12, 9)  # a Wednesday


class Clock:
    def __init__(self, start: date) -> None:
        self.current = start

    def __call__(self) -> date:
        return self.current

    def advance(self, days: int) -> None:
        self.current += timedelta(days=days)


class ScriptedAssistant(OfflineAssistant):
    """Reads with the offline rules; returns the drafts it is given, then the template."""

    name = "scripted"

    def __init__(self) -> None:
        self.drafts: list[str] = []
        self.issues_seen: list[list[str]] = []
        self.briefs = []
        self.down = False

    def read_message(self, message, question=None):
        if self.down:
            raise AssistantError("The model is down")
        return super().read_message(message, question)

    def draft_reply(self, brief, previous, issues):
        if self.down:
            raise AssistantError("The model is down")
        self.briefs.append(brief)
        self.issues_seen.append(issues)
        return self.drafts.pop(0) if self.drafts else super().draft_reply(brief, previous, issues)


@pytest.fixture()
def clock() -> Clock:
    return Clock(TODAY)


@pytest.fixture()
def assistant() -> ScriptedAssistant:
    return ScriptedAssistant()


@pytest.fixture()
def desk(assistant, clock, tmp_path):
    desk = Desk(assistant, tmp_path, today=clock)
    seed_demo(desk, TODAY)
    yield desk
    desk.close()


@pytest.fixture()
def client(desk):
    with TestClient(create_app(Settings(_env_file=None, APP_ENV="test"), desk)) as client:
        yield client
