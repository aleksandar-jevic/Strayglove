"""Measure how well the assistant reads reports, on labelled examples.

    strayglove-evals                 # the assistant configured in .env
    strayglove-evals --offline       # the keyword baseline
    strayglove-evals --min 0.9       # exit with 1 below 90%, for CI

Facts are scored after the checks in desk/facts.py, because that is what matching uses.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from importlib.resources import files

from strayglove.config import get_settings
from strayglove.desk.assistant import Assistant, OfflineAssistant, build_assistant
from strayglove.desk.facts import check_facts
from strayglove.errors import AssistantError
from strayglove.models import Facts

TODAY = date(2026, 12, 9)  # a Wednesday; the labels depend on it
FIELDS = ("category", "colors", "brand", "station", "lost_on")


@dataclass
class Results:
    reports: int = 0
    all_right: int = 0
    failed: int = 0
    right: dict[str, int] = field(default_factory=lambda: dict.fromkeys(FIELDS, 0))
    misses: list[str] = field(default_factory=list)

    @property
    def accuracy(self) -> float:
        """Share of all fields that were read correctly."""
        return sum(self.right.values()) / (self.reports * len(FIELDS)) if self.reports else 0.0


def load_examples() -> list[tuple[str, Facts]]:
    lines = files("strayglove").joinpath("eval_reports.jsonl").read_text("utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    return [(row.pop("text"), Facts.model_validate(row)) for row in rows]


def evaluate(assistant: Assistant, examples: Sequence[tuple[str, Facts]]) -> Results:
    results = Results()
    for number, (text, expected) in enumerate(examples, 1):
        results.reports += 1
        try:
            facts, _ = check_facts(assistant.read_message(text), text, TODAY)
        except AssistantError as exc:
            results.failed += 1
            results.misses.append(f"#{number}: {exc.message}")
            continue

        wrong = []
        for name in FIELDS:
            got, want = getattr(facts, name), getattr(expected, name)
            if _same(got, want):
                results.right[name] += 1
            else:
                wrong.append(f"{name} {_show(got)}, expected {_show(want)}")
        results.all_right += not wrong
        if wrong:
            results.misses.append(f"#{number}: {'; '.join(wrong)}")
    return results


def _same(got: object, want: object) -> bool:
    if isinstance(got, list) and isinstance(want, list):
        return set(got) == set(want)
    if isinstance(got, str) and isinstance(want, str):
        return got.casefold() == want.casefold()
    return got == want


def _show(value: object) -> str:
    return ", ".join(value) or "none" if isinstance(value, list) else str(value or "none")


def report(name: str, results: Results) -> str:
    total = results.reports
    lines = [f"Assistant: {name}", f"Reports:   {total}", ""]
    lines += [f"  {f:<10} {n:>3}/{total}  {n / total:>5.0%}" for f, n in results.right.items()]
    lines += [
        "",
        f"  fields     {results.accuracy:.1%}",
        f"  all right  {results.all_right}/{total} reports",
    ]
    if results.failed:
        lines.append(f"  failed     {results.failed}")
    if results.misses:
        lines += ["", "Misses:", *(f"  {miss}" for miss in results.misses)]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="strayglove-evals", description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", help="score the keyword baseline")
    parser.add_argument("--min", type=float, default=0.0, help="fail below this field accuracy")
    args = parser.parse_args(argv)

    assistant = OfflineAssistant() if args.offline else build_assistant(get_settings())
    results = evaluate(assistant, load_examples())
    print(report(assistant.name, results))
    return 0 if results.accuracy >= args.min else 1


if __name__ == "__main__":
    sys.exit(main())
