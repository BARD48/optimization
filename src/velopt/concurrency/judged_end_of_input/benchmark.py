"""Inputs of several fragments, some with a long pause in the middle, in simulated time."""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.concurrency.judged_end_of_input import baseline, optimized
from velopt.concurrency.judged_end_of_input.optimized import CompleteInput, Question

SHORT = 0.5
LONG = 3.0
JUDGE_SECONDS = 0.2
JUDGE_ERRORS = 0.08


@dataclass(frozen=True)
class Fragment:
    number: int
    last: bool
    #: When it arrives, after the fragment before it.
    after: float


@dataclass(frozen=True)
class Outcome:
    fragments: list[int]
    waits: list[float]
    cut: int
    questions: int


def _stream(inputs: int, hesitation: float = 0.15) -> list[Fragment]:
    """Fragments are 0.1 to 0.4 seconds apart; sometimes the speaker stops to think."""
    pick = random.Random(inputs)
    stream: list[Fragment] = []
    for _ in range(inputs):
        parts = pick.randint(1, 5)
        for part in range(parts):
            after = pick.uniform(0.1, 0.4)
            if part == 0:
                after = 5.0
            elif pick.random() < hesitation:
                after = pick.uniform(0.7, 2.2)
            stream.append(Fragment(len(stream), part == parts - 1, after))
    return stream


def _run(make: Callable[[], Any], *, answers: bool = True) -> Callable[[list[Fragment]], Outcome]:
    def run(stream: list[Fragment]) -> Outcome:
        end = make()
        pick = random.Random(7)
        now = last_at = 0.0
        given: list[int] = []
        waits: list[float] = []
        pending: list[tuple[float, Question[Fragment], bool]] = []
        cut = questions = 0

        def until(limit: float) -> None:
            nonlocal now, cut, questions
            while True:
                step = end.poll(now)
                if isinstance(step, CompleteInput):
                    given.extend(f.number for f in step.pieces)
                    if step.pieces[-1].last:
                        waits.append(now - last_at)
                    else:
                        cut += 1
                elif step is not None:
                    questions += 1
                    if answers:
                        verdict = step.pieces[-1].last != (pick.random() < JUDGE_ERRORS)
                        pending.append((now + JUDGE_SECONDS, step, verdict))
                else:
                    due = end.next_due()
                    if pending and (due is None or pending[0][0] <= due) and pending[0][0] <= limit:
                        now, question, verdict = pending.pop(0)
                        end.answer(question, verdict, now)
                    elif due is not None and due <= limit:
                        now = max(now, due)
                    else:
                        return

        for fragment in stream:
            arrival = last_at + fragment.after
            until(arrival)
            now = last_at = arrival
            end.add(fragment, now)
        until(float("inf"))
        return Outcome(given, waits, cut, questions)

    return run


def _judged() -> optimized.EndOfInput[Fragment]:
    return optimized.EndOfInput(
        quiet=0.3, minimum=0.4, again=1.2, long_quiet=LONG, size=lambda fragment: 1
    )


SUITE = Suite(
    technique="concurrency.judged_end_of_input",
    variants=(
        Variant("long silence limit", _run(lambda: baseline.SilenceLimit(LONG))),
        Variant("short silence limit", _run(lambda: baseline.SilenceLimit(SHORT))),
        Variant("judged", _run(_judged)),
        Variant("judge never answers", _run(_judged, answers=False)),
    ),
    datasets={
        "small": lambda: _stream(40),
        "medium": lambda: _stream(400),
        "large": lambda: _stream(3000),
        "no hesitation": lambda: _stream(400, hesitation=0.0),
    },
    equivalent=lambda expected, result: expected.fragments == result.fragments,
    observe=lambda outcome: {
        "mean_wait_s": sum(outcome.waits) / max(1, len(outcome.waits)),
        "cut_off": outcome.cut,
        "questions": outcome.questions,
    },
    time_is_secondary=True,
    notes="simulated seconds from the last fragment to the close, and inputs cut in the middle",
)
