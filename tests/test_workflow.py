"""The whole workflow through the HTTP API."""

import pytest

from strayglove.desk.service import Desk
from strayglove.models import ReviewDecision

UMBRELLA = "I left my navy umbrella at Linden Park yesterday, it has a wooden handle"


def submit(client, text=UMBRELLA, name="Mia Chen"):
    response = client.post("/api/v1/reports", json={"contact_name": name, "text": text})
    assert response.status_code == 201, response.text
    return response.json()


def post(client, report, action, **body):
    return client.post(f"/api/v1/reports/{report['id']}/{action}", json=body)


def item_status(client, item_id):
    return client.get(f"/api/v1/items/{item_id}").json()["status"]


def test_report_to_handover(client):
    assert client.get("/health").json()["assistant"] == "scripted"
    report = submit(client)
    assert report["status"] == "review"
    assert report["reference"] == "SG-0001"
    assert report["match"]["item_id"] == 1
    assert "described alike: wooden, handle" in report["match"]["reasons"]
    assert report["reply"] is None
    assert item_status(client, 1) == "held"

    approved = post(client, report, "review", decision="approve").json()
    assert approved["status"] == "awaiting_proof"
    assert approved["reply"] == report["draft"]
    assert item_status(client, 1) == "reserved"

    done = post(client, report, "handover", proof_ok=True).json()
    assert done["status"] == "returned"
    assert item_status(client, 1) == "returned"
    assert post(client, report, "handover", proof_ok=True).status_code == 409


def test_desk_asks_for_what_is_missing(client, clock):
    report = submit(client, "I've lost my green backpack")
    assert report["status"] == "needs_info"
    assert report["question"] == "Which day did you lose it?"

    # "Friday" is worked out from the day of the answer, not of the first message.
    clock.advance(1)
    answered = post(client, report, "answer", text="Last Friday, at Harbour Gate").json()
    assert answered["facts"]["lost_on"] == "2026-12-04"
    assert answered["status"] == "review"
    assert answered["match"]["item_id"] == 5
    assert post(client, report, "answer", text="Hello?").status_code == 409


def test_bad_drafts_go_back_with_the_reasons(client, assistant):
    assistant.drafts = ["We found your Fulton umbrella!"]
    report = submit(client)
    first, second = assistant.issues_seen
    assert first == []
    assert any("Fulton" in issue for issue in second)
    assert report["status"] == "review"
    assert "Fulton" not in report["draft"]
    assert report["notes"][0].startswith("Draft 1 held back")


def test_standard_reply_after_three_bad_drafts(client, assistant):
    assistant.drafts = ["Come and get it."] * 5
    report = submit(client)
    assert len(assistant.drafts) == 2
    assert report["draft_source"] == "template"
    assert "What is engraved on the handle?" in report["draft"]
    assert report["notes"][-1] == "Used the standard reply instead."


def test_rejecting_a_match_tries_the_next_item(client):
    report = submit(client, "Lost my black umbrella at Mill Street two days ago")
    assert report["match"]["item_id"] == 2

    rejected = post(client, report, "review", decision="reject").json()
    assert rejected["status"] == "open"
    assert rejected["excluded"] == [2]
    assert rejected["match"] is None
    assert rejected["draft"] is None

    # A new umbrella comes in; the desk says which open report it could belong to.
    added = client.post(
        "/api/v1/items",
        json={
            "category": "umbrella",
            "colors": ["Black"],
            "station": "mill street",
            "description": "Short umbrella",
            "proof_question": "What is on the strap?",
            "proof_answer": "a bell",
        },
    ).json()
    assert added["item"]["station"] == "Mill Street"
    assert [r["reference"] for r in added["open_reports"]] == [report["reference"]]

    rematched = post(client, report, "rematch").json()
    assert rematched["status"] == "review"
    assert rematched["match"]["item_id"] == added["item"]["id"]


def test_wrong_proof_puts_the_item_back(client):
    report = submit(client)
    post(client, report, "review", decision="approve")
    result = post(client, report, "handover", proof_ok=False).json()
    assert result["status"] == "open"
    assert result["excluded"] == [1]
    assert result["reply"] is None
    assert item_status(client, 1) == "held"


def test_two_reports_cannot_both_get_an_item(client):
    first, second = submit(client), submit(client, name="Ben Hale")
    assert post(client, first, "review", decision="approve").status_code == 200
    late = post(client, second, "review", decision="approve")
    assert late.status_code == 409
    assert late.json()["detail"] == "Item 1 is reserved, not held"
    assert post(client, second, "review", decision="reject").json()["status"] == "open"


def test_staff_edits_go_through_the_guard_too(client):
    report = submit(client)
    leak = post(client, report, "review", decision="approve", text="It's a Fulton. Come by.")
    assert leak.status_code == 400
    assert "Fulton" in leak.json()["detail"]
    assert item_status(client, 1) == "held"

    edited = report["draft"] + "\n\nMind how you go!"
    approved = post(client, report, "review", decision="approve", text=edited).json()
    assert approved["reply"] == edited


def test_model_failures(client, assistant):
    assistant.down = True
    failed = client.post("/api/v1/reports", json={"contact_name": "Mia", "text": UMBRELLA})
    assert failed.status_code == 502
    assert client.get("/api/v1/reports").json() == []

    # Once a report is read, a model failure costs the custom draft, not the match.
    assistant.down = False
    report = submit(client, "I lost a brown wallet at University")
    assert report["status"] == "needs_info"
    assistant.down = True
    assert post(client, report, "answer", text="yesterday").status_code == 502
    assert client.get(f"/api/v1/reports/{report['id']}").json()["status"] == "needs_info"
    assistant.down = False
    assert len(post(client, report, "answer", text="4 days ago").json()["messages"]) == 2


def test_draft_failure_falls_back_to_the_standard_reply(client, assistant, monkeypatch):
    def fail(*_args):
        assistant.down = True
        return type(assistant).draft_reply(assistant, *_args)

    monkeypatch.setattr(assistant, "draft_reply", fail)
    report = submit(client)
    assert report["status"] == "review"
    assert report["draft_source"] == "template"
    assert "The model is down" in report["notes"][-1]


def test_a_paused_review_survives_a_restart(client, desk, assistant, clock, tmp_path):
    report = submit(client)
    desk.close()

    reopened = Desk(assistant, tmp_path, today=clock)
    try:
        assert reopened.get_report(report["id"]).status == "review"
        approved = reopened.review(report["id"], ReviewDecision(decision="approve"))
        assert approved.reply == report["draft"]
    finally:
        reopened.close()


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"station": "Paddington"}, 400),
        ({"found_on": "2026-12-10"}, 400),
        ({"colors": ["see-through"]}, 400),
        ({"category": "boat"}, 422),
    ],
)
def test_bad_items_are_refused(client, change, status):
    new = {
        "category": "keys",
        "station": "Eastfield",
        "description": "Two keys",
        "proof_question": "What shape is the fob?",
        "proof_answer": "a fish",
    }
    assert client.post("/api/v1/items", json=new | change).status_code == status


def test_unknown_ids_are_404(client):
    assert client.get("/api/v1/items/99").status_code == 404
    assert client.post("/api/v1/reports/99/rematch").status_code == 404
