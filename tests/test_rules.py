"""Dates, fact checks, matching and the reply guard: plain functions, no model."""

from datetime import date

import pytest

from strayglove.desk.dates import resolve_day
from strayglove.desk.facts import check_facts, missing_question
from strayglove.desk.matching import best_match, score_item
from strayglove.desk.replies import make_brief, reply_issues, template_reply
from strayglove.desk.vocabulary import colors_in, find_station
from strayglove.models import Category, Facts, FoundItem, ItemStatus, ReadFacts

TODAY = date(2026, 12, 9)  # a Wednesday


def read(**fields) -> ReadFacts:
    empty = dict(category=None, colors=[], brand=None, station=None, when=None, keywords=[])
    return ReadFacts(**empty | fields)


def item(**fields) -> FoundItem:
    base = dict(
        id=1,
        category=Category.UMBRELLA,
        colors=["blue"],
        brand="Fulton",
        station="Linden Park",
        found_on=date(2026, 12, 8),
        description="Folding umbrella with a wooden handle",
        proof_question="What is engraved on the handle?",
        proof_answer="R.H. 1998",
    )
    return FoundItem(**base | fields)


FACTS = Facts(
    category=Category.UMBRELLA, colors=["blue"], station="Linden Park", lost_on=date(2026, 12, 8)
)


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("this morning", date(2026, 12, 9)),
        ("yesterday evening", date(2026, 12, 8)),
        ("the day before yesterday", date(2026, 12, 7)),
        ("two days ago", date(2026, 12, 7)),
        ("a week ago", date(2026, 12, 2)),
        ("on Tuesday", date(2026, 12, 8)),
        ("last Wednesday", date(2026, 12, 2)),  # said on a Wednesday
        ("Thursday", date(2026, 12, 3)),
        ("Tuesday last week", date(2026, 12, 1)),
        ("3rd of December", date(2026, 12, 3)),
        ("December 20", date(2025, 12, 20)),  # still to come this year
        ("2026-12-01", date(2026, 12, 1)),
        ("2026-12-24", None),
        ("31 February", None),
        ("a while back", None),
    ],
)
def test_days_are_worked_out_from_the_riders_words(phrase, expected):
    assert resolve_day(phrase, TODAY) == expected


def test_vocabulary_maps_to_what_the_desk_files():
    assert colors_in("navy with silver trim, very blue") == ["blue", "grey"]
    assert find_station("Castel Hill station") == "Castle Hill"
    assert find_station("Paddington") is None


def test_facts_the_message_does_not_support_are_dropped():
    message = "I lost my navy umbrella at Eastfeild yesterday, wooden handle"
    facts, notes = check_facts(
        read(
            category="umbrella",
            colors=["navy", "red"],
            brand="Fulton",
            station="Eastfeild",
            when="last Sunday",
            keywords=["wooden", "handle", "leather", "navy"],
        ),
        message,
        TODAY,
    )
    assert facts.colors == ["blue"]
    assert facts.brand is None
    assert facts.station == "Eastfield"
    assert facts.lost_on is None
    assert facts.keywords == ["wooden", "handle"]
    assert len(notes) == 3
    assert missing_question(facts) == "Which day did you lose it?"


def test_later_messages_add_to_what_is_known():
    known = Facts(category=Category.BAG, colors=["green"], keywords=["badges"])
    facts, _ = check_facts(read(when="yesterday", brand="null"), "It was yesterday", TODAY, known)
    assert facts == known.model_copy(update={"lost_on": date(2026, 12, 8)})
    assert missing_question(facts) is None


def test_scores_explain_themselves():
    match = score_item(FACTS, item())
    assert match.score == 100
    assert match.reasons == ["colour: blue", "same station: Linden Park", "found the same day"]

    # 0 of 30 for colour, 12 of 20 for the station, 10 of 10 for the day.
    worse = score_item(FACTS, item(colors=["red"], station="University"))
    assert worse.score == 37
    assert worse.reasons[0] == "colour differs: red"


def test_impossible_items_and_thin_evidence_do_not_match():
    assert score_item(FACTS, item(category=Category.BAG)) is None
    assert score_item(FACTS, item(found_on=date(2026, 12, 7))) is None  # found before it was lost
    thin = Facts(category=Category.UMBRELLA, station="Linden Park", lost_on=date(2026, 12, 8))
    assert score_item(thin, item()).score == 50


def test_best_match_skips_taken_and_ruled_out_items():
    items = [item(id=1), item(id=2, station="University"), item(id=3)]
    assert best_match(FACTS, items).item_id == 1
    assert best_match(FACTS, items, excluded=[1]).item_id == 3
    items[2] = item(id=3, status=ItemStatus.RESERVED)
    assert best_match(FACTS, items, excluded=[1]).item_id == 2
    assert best_match(FACTS, items, excluded=[1, 2]) is None


def test_template_always_passes_the_guard():
    brief = make_brief("SG-0001", "Mia Brown", FACTS, item(colors=["blue", "brown"]))
    assert reply_issues(template_reply(brief), brief, FACTS, item(colors=["blue", "brown"])) == []


@pytest.mark.parametrize(
    ("change", "issue"),
    [
        (lambda t: t.replace("SG-0001", ""), "Include the reference"),
        (lambda t: t.replace("engraved", "written"), "Include this question"),
        (lambda t: t + " It's the Fulton one.", "Fulton"),
        (lambda t: t + " It says R.H. 1998.", "the answer to the question"),
        (lambda t: t + " Good news, we’ve found your umbrella!", "may be theirs"),
        (lambda t: t + " Call 020 7946 0000.", "phone numbers"),
        (lambda t: t + " really" * 100, "120 words or fewer"),
    ],
)
def test_guard_catches(change, issue):
    brief = make_brief("SG-0001", "Mia Chen", FACTS, item())
    issues = reply_issues(change(template_reply(brief)), brief, FACTS, item())
    assert len(issues) == 1
    assert issue in issues[0]


def test_the_brief_holds_nothing_the_rider_did_not_say():
    brief = repr(make_brief("SG-0001", "Mia Chen", FACTS, item()))
    assert "Fulton" not in brief
    assert "1998" not in brief
