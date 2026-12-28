"""Calls of different length against a caller that gives up after ten seconds."""

from __future__ import annotations

import hashlib
import json
import random
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.accept_then_deliver import AcceptDesk, verify_delivery
from velopt.reliability.accept_then_deliver.baseline import hold_open

PATIENCE = 10.0
SECRET = b"a benchmark secret of enough length"
ADDRESS = "http://127.0.0.1:1/done"


@dataclass(frozen=True)
class Outcome:
    answers: dict[str, str]
    works: int
    longest_seconds_held: float


def _calls(count: int) -> list[tuple[str, float]]:
    pick = random.Random(3)
    return [(f"call-{n}", pick.uniform(1, 30)) for n in range(count)]


def _work(name: str) -> str:
    return hashlib.sha256(name.encode()).hexdigest()


def _hold(calls: list[tuple[str, float]]) -> Outcome:
    answers, works, longest = {}, 0, 0.0
    for name, seconds in calls:
        held = hold_open(_work, name, seconds=seconds, patience=PATIENCE)
        works += held.works
        longest = max(longest, min(seconds, PATIENCE))
        if held.result is not None:
            answers[name] = held.result
    return Outcome(answers, works, longest)


def _accept(calls: list[tuple[str, float]]) -> Outcome:
    received: dict[str, str] = {}
    works = 0

    def send(url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> int:
        call_id = verify_delivery(SECRET, headers, body)
        received.setdefault(call_id, json.loads(body)["result"])  # repeats are dropped
        return 200

    def work(name: str) -> str:
        nonlocal works
        works += 1
        return _work(name)

    with (
        tempfile.TemporaryDirectory() as folder,
        AcceptDesk(
            Path(folder) / "desk.db", secret=SECRET, allowed=lambda url: True, send=send
        ) as desk,
    ):
        names = {}
        for name, _ in calls:
            for _attempt in range(2):  # the answer to the first one was lost
                names[desk.accept("bench", name, name, ADDRESS).call_id] = name
        while desk.work_one(work):
            pass
    return Outcome({names[call]: result for call, result in received.items()}, works, 0.0)


def _same(expected: Outcome, result: Outcome) -> bool:
    """Whatever the holding caller got, the other got as well."""
    return all(result.answers.get(name) == value for name, value in expected.answers.items())


SUITE = Suite(
    technique="reliability.accept_then_deliver",
    variants=(Variant("hold open", _hold), Variant("accept, then deliver", _accept)),
    datasets={"small": lambda: _calls(2), "medium": lambda: _calls(4), "large": lambda: _calls(8)},
    equivalent=_same,
    observe=lambda o: {
        "answered": len(o.answers),
        "works_run": o.works,
        "longest_seconds_held": round(o.longest_seconds_held, 1),
    },
    time_is_secondary=True,
    notes="durations and patience are simulated; the desk writes to the disk and is slower",
)
