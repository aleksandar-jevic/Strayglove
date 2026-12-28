"""Check what the model read against the message it read it from."""

from __future__ import annotations

from datetime import date

from strayglove.desk.dates import resolve_day
from strayglove.desk.vocabulary import colors_in, find_station, stem, words
from strayglove.models import Facts, ReadFacts

MAX_KEYWORDS = 6

_QUESTIONS = {
    "category": "What did you lose?",
    "lost_on": "Which day did you lose it?",
}


def check_facts(
    read: ReadFacts, message: str, sent_on: date, known: Facts | None = None
) -> tuple[Facts, list[str]]:
    """Keep only what the message supports, on top of what earlier messages said.

    Returns the facts and a note for everything that was dropped.
    """
    known = known or Facts()
    notes: list[str] = []
    said = " ".join(words(message))

    def in_message(value: str) -> bool:
        return f" {' '.join(words(value))} " in f" {said} "

    mentioned = colors_in(message)
    colors = [c for c in colors_in(" ".join(read.colors)) if c in mentioned]
    for value in read.colors:
        if not set(colors_in(value)) & set(mentioned):
            notes.append(f"Ignored colour '{value}': not in the message")

    brand = _clean(read.brand)
    if brand and not in_message(brand):
        notes.append(f"Ignored brand '{brand}': not in the message")
        brand = None

    station = None
    if name := _clean(read.station):
        station = find_station(name)
        if station is None:
            notes.append(f"'{name}' isn't a station on this line")

    lost_on = None
    if when := _clean(read.when):
        if not in_message(when):
            notes.append(f"Ignored day '{when}': not in the message")
        elif (lost_on := resolve_day(when, sent_on)) is None:
            notes.append(f"Couldn't work out which day '{when}' is")

    used = {stem(w) for w in words(f"{brand or ''} {station or ''}")}
    keywords = [
        word
        for word in dict.fromkeys(w for k in read.keywords for w in words(k))
        if len(word) > 2 and in_message(word) and not colors_in(word) and stem(word) not in used
    ]

    facts = Facts(
        category=read.category or known.category,
        colors=colors or known.colors,
        brand=brand or known.brand,
        station=station or known.station,
        lost_on=lost_on or known.lost_on,
        keywords=list(dict.fromkeys(known.keywords + keywords))[:MAX_KEYWORDS],
    )
    return facts, notes


def missing_question(facts: Facts) -> str | None:
    """What to ask when there isn't enough to search with."""
    asks = [ask for field, ask in _QUESTIONS.items() if getattr(facts, field) is None]
    return " ".join(asks) or None


def _clean(value: str | None) -> str | None:
    """Models sometimes write 'none' or 'null' as text."""
    value = (value or "").strip()
    return None if value.casefold() in {"", "none", "null", "unknown", "n/a"} else value
