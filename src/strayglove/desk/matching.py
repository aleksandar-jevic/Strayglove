"""Score found items against a report. No model: staff can see exactly why something matched."""

from __future__ import annotations

from collections.abc import Collection, Iterable

from strayglove.desk.vocabulary import stem, stops_between, words
from strayglove.models import Facts, FoundItem, ItemStatus, Match

MIN_SCORE = 60
MAX_DAYS_APART = 14
# With fewer points than this in play, a match can't score above THIN_CAP.
THIN_EVIDENCE = 40
THIN_CAP = 50


def score_item(facts: Facts, item: FoundItem) -> Match | None:
    """How well an item fits, as a share of the points the evidence allows (0–100).

    A detail counts only when both sides mention it, so a short report isn't punished
    for what it leaves out. Returns None if the item can't be the one.
    """
    if facts.category is None or facts.lost_on is None or item.category != facts.category:
        return None
    days = (item.found_on - facts.lost_on).days
    if not 0 <= days <= MAX_DAYS_APART:
        return None

    earned = possible = 0
    reasons: list[str] = []

    def add(points: int, out_of: int, reason: str) -> None:
        nonlocal earned, possible
        earned += points
        possible += out_of
        reasons.append(reason)

    if facts.colors and item.colors:
        shared = [c for c in facts.colors if c in item.colors]
        if shared:
            add(30 * len(shared) // len(facts.colors), 30, f"colour: {', '.join(shared)}")
        else:
            add(0, 30, f"colour differs: {', '.join(item.colors)}")

    if facts.brand and item.brand:
        same = facts.brand.casefold() == item.brand.casefold()
        add(
            25 if same else 0,
            25,
            f"brand: {item.brand}" if same else f"brand differs: {item.brand}",
        )

    if facts.station:
        stops = stops_between(facts.station, item.station)
        if stops == 0:
            add(20, 20, f"same station: {item.station}")
        elif stops <= 2:
            add(12, 20, f"{stops} stop{'s' * (stops > 1)} away: {item.station}")
        else:
            add(0, 20, f"{stops} stops away: {item.station}")

    when = "the same day" if days == 0 else f"{days} day{'s' * (days > 1)} later"
    add(10 if days <= 1 else 6 if days <= 3 else 2, 10, f"found {when}")

    described = {stem(w) for w in words(item.description)}
    if hits := [k for k in facts.keywords if stem(k) in described]:
        add(15, 15, f"described alike: {', '.join(hits)}")

    score = round(100 * earned / possible)
    if possible < THIN_EVIDENCE:
        score = min(score, THIN_CAP)
    return Match(item_id=item.id, score=score, reasons=reasons)


def best_match(
    facts: Facts, items: Iterable[FoundItem], excluded: Collection[int] = ()
) -> Match | None:
    """The best held item at or above MIN_SCORE; ties go to the one found first."""
    matches = [
        (match, item)
        for item in items
        if item.status is ItemStatus.HELD and item.id not in excluded
        if (match := score_item(facts, item)) and match.score >= MIN_SCORE
    ]
    if not matches:
        return None
    return min(matches, key=lambda m: (-m[0].score, m[1].found_on, m[1].id))[0]
