"""Configured patterns on ordinary and on hostile text, with and without a check in front."""

from __future__ import annotations

from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.reliability.regex_guard import baseline
from velopt.reliability.regex_guard.optimized import UnsafePattern, compile_guarded

GOOD = (
    (r"^\d{4}-\d{2}-\d{2}$", "2024-02-30"),
    (r"[\w.+-]+@[\w-]+\.[\w.-]+", "write to someone@example.org today"),
    (r"ERROR.*timeout", "ERROR while reading: timeout"),
    (r'"(?:[^"\\]|\\.)*"', r'say "hello \"you\"" twice'),
    (r"\d{1,3}(?:\.\d{1,3}){3}", "no address here"),
)
BAD = (r"(a+)+$", r"^(a|aa)+$", r"([a-z]+)*\d")


@dataclass(frozen=True)
class Work:
    #: Length of the text on which the bad patterns try all their ways. It never matches.
    hostile: int


@dataclass(frozen=True)
class Found:
    matches: list[bool]
    refused: int


def _straight(work: Work) -> Found:
    hostile = "a" * work.hostile + "!"
    cases = [*GOOD, *((pattern, hostile) for pattern in BAD)]
    return Found([baseline.search(pattern, text) for pattern, text in cases], 0)


def _guarded(work: Work) -> Found:
    hostile = "a" * work.hostile + "!"
    matches, refused = [], 0
    for pattern, text in (*GOOD, *((pattern, hostile) for pattern in BAD)):
        try:
            matches.append(compile_guarded(pattern).search(text) is not None)
        except UnsafePattern:
            matches.append(False)
            refused += 1
    return Found(matches, refused)


SUITE = Suite(
    technique="reliability.regex_guard",
    variants=(Variant("search directly", _straight), Variant("check first", _guarded)),
    datasets={"small": lambda: Work(12), "medium": lambda: Work(17), "large": lambda: Work(20)},
    equivalent=lambda a, b: a.matches == b.matches,
    observe=lambda found: {"refused": found.refused},
    notes="three more characters of hostile text take about eight times as long without the check",
)
