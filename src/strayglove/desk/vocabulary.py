"""Fixed lists: the line's stations and the colours the desk files items under."""

from __future__ import annotations

import re
from difflib import get_close_matches

# In line order; matching uses the distance between stops.
STATIONS = (
    "Harbour Gate",
    "Mill Street",
    "Corn Exchange",
    "Linden Park",
    "University",
    "Castle Hill",
    "Weir Bridge",
    "Eastfield",
)

COLORS: dict[str, tuple[str, ...]] = {
    "black": ("charcoal",),
    "white": ("cream", "ivory"),
    "grey": ("gray", "silver"),
    "red": ("maroon", "burgundy", "crimson", "scarlet"),
    "blue": ("navy", "turquoise", "teal"),
    "green": ("olive", "khaki"),
    "yellow": ("mustard", "gold", "golden"),
    "orange": (),
    "brown": ("tan", "beige", "camel"),
    "pink": (),
    "purple": ("lilac", "violet", "mauve"),
}

_COLOR_WORDS = {word: name for name, extra in COLORS.items() for word in (name, *extra)}


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.casefold())


def stem(word: str) -> str:
    """Just enough stemming to match 'stripes' with 'stripe' and 'striped'."""
    for suffix in ("ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            word = word[: -len(suffix)]
            break
    return word.rstrip("e")


def colors_in(text: str) -> list[str]:
    """Filed colour names mentioned in the text, in order: 'navy and grey' → blue, grey."""
    return list(dict.fromkeys(_COLOR_WORDS[w] for w in words(text) if w in _COLOR_WORDS))


def find_station(text: str) -> str | None:
    """The station a name refers to, forgiving small spelling mistakes."""
    by_name = {s.casefold(): s for s in STATIONS}
    name = " ".join(w for w in words(text) if w not in {"station", "stop", "the", "at"})
    hit = get_close_matches(name, by_name, n=1, cutoff=0.8)
    return by_name[hit[0]] if hit else None


def stops_between(a: str, b: str) -> int:
    return abs(STATIONS.index(a) - STATIONS.index(b))
