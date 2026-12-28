"""Demo shelf: items handed in over the last two weeks, dated relative to today."""

from __future__ import annotations

from datetime import date, timedelta

from strayglove.desk.service import Desk
from strayglove.models import Category, FoundItemCreate

# days ago, category, colours, brand, station, description, question, answer
_ITEMS = [
    (1, Category.UMBRELLA, ["blue"], "Fulton", "Linden Park",
     "Folding umbrella with a wooden handle, one bent rib",
     "What is engraved on the handle?", "R.H. 1998"),
    (2, Category.UMBRELLA, ["black"], None, "Mill Street",
     "Long umbrella with a curved handle",
     "What is tied around the handle?", "a green ribbon"),
    (3, Category.WALLET, ["brown"], None, "University",
     "Leather card holder with four slots",
     "Which library is the membership card from?", "Weirside Library"),
    (1, Category.ELECTRONICS, ["black"], "Sony", "Castle Hill",
     "Over-ear headphones in a zip case",
     "What else is in the case?", "a yellow guitar pick"),
    (4, Category.BAG, ["green"], "Fjallraven", "Harbour Gate",
     "Small backpack with a front pocket and two badges",
     "What do the two badges show?", "a heron and a tram"),
    (2, Category.CLOTHING, ["red", "white"], None, "Eastfield",
     "Knitted child's mittens joined by a string",
     "What name is sewn inside?", "Otis"),
    (6, Category.KEYS, [], None, "Corn Exchange",
     "Three keys on a ring with a leather fob",
     "What number is stamped on the fob?", "417"),
    (5, Category.TOY, ["grey"], None, "Weir Bridge",
     "Soft toy rabbit with long ears, well loved",
     "What is the rabbit wearing?", "a striped waistcoat"),
]  # fmt: skip


def seed_demo(desk: Desk, today: date) -> None:
    """Fill an empty shelf; leave an existing one alone."""
    if desk.store.list_items():
        return
    for days_ago, category, colors, brand, station, description, question, answer in _ITEMS:
        desk.add_item(
            FoundItemCreate(
                category=category,
                colors=colors,
                brand=brand,
                station=station,
                found_on=today - timedelta(days=days_ago),
                description=description,
                proof_question=question,
                proof_answer=answer,
            )
        )
