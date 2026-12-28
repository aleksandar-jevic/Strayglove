"""Turn the rider's own words for a day into a date.

The model only copies the words. Weekday arithmetic is easy to get wrong in a model
and easy to get right here.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_MONTHS = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)  # fmt: skip
_NUMBERS = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
_MONTH = "|".join(f"{m}|{m[:3]}" for m in _MONTHS)


def resolve_day(phrase: str, today: date) -> date | None:
    """The past day a phrase means, or None if it is vague, unknown, or in the future."""
    text = phrase.casefold()
    day = _resolve(text, today)
    return day if day is not None and day <= today else None


def _resolve(text: str, today: date) -> date | None:
    if m := re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", text):
        return _date(int(m[1]), int(m[2]), int(m[3]))

    if m := re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({_MONTH})\b", text):
        return _latest(int(m[1]), m[2], today)
    if m := re.search(rf"\b({_MONTH}) (\d{{1,2}})(?:st|nd|rd|th)?\b", text):
        return _latest(int(m[2]), m[1], today)

    if "day before yesterday" in text:
        return today - timedelta(days=2)
    if "yesterday" in text or "last night" in text:
        return today - timedelta(days=1)

    count = "|".join(_NUMBERS)
    if m := re.search(rf"\b(\d{{1,2}}|{count}) (day|week)s? ago\b", text):
        number = int(m[1]) if m[1].isdigit() else _NUMBERS[m[1]]
        return today - timedelta(days=number * (7 if m[2] == "week" else 1))

    for index, name in enumerate(_WEEKDAYS):
        if name in text:
            if "last week" in text:
                monday = today - timedelta(days=today.weekday() + 7)
                return monday + timedelta(days=index)
            # A bare weekday is the most recent one before today.
            return today - timedelta(days=(today.weekday() - index - 1) % 7 + 1)

    if re.search(r"\b(today|tonight|just now|this (morning|afternoon|evening)|hours? ago)\b", text):
        return today
    return None


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _latest(day: int, month_name: str, today: date) -> date | None:
    """The most recent 3 December, which in January was last year."""
    month = next(i for i, m in enumerate(_MONTHS, 1) if m.startswith(month_name[:3]))
    this_year = _date(today.year, month, day)
    if this_year is not None and this_year <= today:
        return this_year
    return _date(today.year - 1, month, day)
