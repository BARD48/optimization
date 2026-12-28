"""Edits to a rule that has a copy: harmless ones, gross ones and some that examples do not show."""

from __future__ import annotations

import random
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from velopt.bench import Suite, Variant
from velopt.reliability.pinned_copies import baseline, optimized

RULE = '''def allowed(size, kind):
    """Which files are taken."""
    if kind in ("exe", "dll"):
        return False
    return 0 < size <= 1000
'''
COPY = """def allowed_fast(size, kind):
    return kind not in {"exe", "dll"} and 0 < size <= 1000
"""
EXAMPLES = [(0, "txt"), (10, "txt"), (900, "pdf"), (5000, "txt"), (10, "exe"), (10, "dll")]
EDITS = {
    "harmless": (
        RULE.replace("0 < size", "0  <  size"),
        RULE.replace("return False", "return False  # never"),
        RULE.replace("Which files are taken.", "Which files are let in."),
    ),
    "gross": (
        RULE.replace("1000", "100"),
        RULE.replace('"exe", ', ""),
        RULE.replace("return False", "return True"),
    ),
    "hidden": (
        RULE.replace("<= 1000", "< 1000"),
        RULE.replace('"dll")', '"dll", "bat")'),
        RULE.replace("1000", "1024"),
    ),
}


@dataclass(frozen=True)
class Edited:
    folder: Path
    edits: list[tuple[str, str]]


@dataclass(frozen=True)
class Outcome:
    """For each edit its kind and whether the check failed."""

    alarms: list[tuple[str, bool]]

    def share(self, kind: str) -> float:
        rings = [alarm for each, alarm in self.alarms if each == kind]
        return round(sum(rings) / len(rings), 2)


def _edits(count: int) -> list[tuple[str, str]]:
    pick = random.Random(count)
    kinds = [kind for kind in EDITS for _ in range(count // 3)]
    return [(kind, pick.choice(EDITS[kind])) for kind in kinds]


def _setup(edits: list[tuple[str, str]]) -> Edited:
    folder = Path(tempfile.mkdtemp())
    (folder / "rules.py").write_text(RULE, encoding="utf-8")
    (folder / "fast.py").write_text(COPY, encoding="utf-8")
    _pin(folder).review("both refuse programs and sizes above 1000")
    return Edited(folder, edits)


def _pin(folder: Path) -> optimized.RulePin:
    return optimized.RulePin(
        "allowed files",
        [
            optimized.Definition("rules.py", "allowed"),
            optimized.Definition("fast.py", "allowed_fast"),
        ],
        store=folder / "pins.json",
        root=folder,
    )


def _by_examples(folder: Path) -> bool:
    scope: dict[str, Any] = {}
    for name in ("rules.py", "fast.py"):
        exec((folder / name).read_text(encoding="utf-8"), scope)
    return not baseline.agree_on_examples(scope["allowed"], scope["allowed_fast"], EXAMPLES)


def _by_fingerprint(folder: Path) -> bool:
    try:
        _pin(folder).check()
    except optimized.RuleChanged:
        return True
    return False


def _check(alarm: Callable[[Path], bool]) -> Callable[[Edited], Outcome]:
    def run(given: Edited) -> Outcome:
        alarms = []
        for kind, text in given.edits:
            (given.folder / "rules.py").write_text(text, encoding="utf-8")
            alarms.append((kind, alarm(given.folder)))
        return Outcome(alarms)

    return run


def _same_where_examples_can_tell(expected: Outcome, result: Outcome) -> bool:
    def known(outcome: Outcome) -> list[tuple[str, bool]]:
        return [each for each in outcome.alarms if each[0] != "hidden"]

    return known(expected) == known(result)


def _variant(name: str, alarm: Callable[[Path], bool]) -> Variant:
    return Variant(
        name, _check(alarm), setup=_setup, teardown=lambda given: shutil.rmtree(given.folder)
    )


SUITE = Suite(
    technique="reliability.pinned_copies",
    variants=(
        _variant("compare on examples", _by_examples),
        _variant("pinned fingerprints", _by_fingerprint),
    ),
    datasets={
        "small": lambda: _edits(12),
        "medium": lambda: _edits(90),
        "large": lambda: _edits(300),
    },
    equivalent=_same_where_examples_can_tell,
    observe=lambda outcome: {
        "hidden_changes_noticed": outcome.share("hidden"),
        "gross_changes_noticed": outcome.share("gross"),
        "alarms_for_harmless_edits": outcome.share("harmless"),
    },
    time_is_secondary=True,
    notes="shares from 0 to 1; both must agree on the harmless and the gross edits",
)
