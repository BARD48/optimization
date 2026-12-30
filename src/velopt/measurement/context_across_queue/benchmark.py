"""Jobs through a queue with retries, traced with and without a stored identity."""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.measurement.context_across_queue import baseline, optimized


@dataclass(frozen=True)
class Traced:
    outcomes: list[tuple[int, int]]
    joined_share: float
    wait_spans: int


def _run(jobs: list[int], kind: type[optimized.QueueTrace]) -> Traced:
    spans: list[optimized.QueueSpan] = []
    trace = kind(spans.append)
    queue: deque[tuple[int, int, dict[str, object]]] = deque()
    origin: dict[int, str] = {}
    for number in range(len(jobs)):
        with trace.span("request") as context:
            origin[number] = context.trace_id
            queue.append((number, 1, dict(trace.carrier())))
    outcomes, joined, attempts = [], 0, 0
    while queue:
        number, attempt, carrier = queue.popleft()
        with trace.carry_trace(carrier, "work", attempt=attempt) as context:
            attempts += 1
            joined += context.trace_id == origin[number]
        if attempt <= jobs[number]:  # this attempt "failed"
            queue.append((number, attempt + 1, trace.requeued(carrier)))
        else:
            outcomes.append((number, attempt))
    waits = sum(span.name == "queue wait" for span in spans)
    return Traced(sorted(outcomes), joined / attempts, waits)


def failures(count: int, seed: int = 1) -> list[int]:
    """For each job how often it fails before it succeeds."""
    pick = random.Random(seed)
    return [pick.choice((0, 0, 0, 0, 1, 2)) for _ in range(count)]


SUITE = Suite(
    technique="measurement.context_across_queue",
    variants=(
        Variant("new root in the worker", lambda jobs: _run(jobs, baseline.NewRootTrace)),
        Variant("identity stored with the job", lambda jobs: _run(jobs, optimized.QueueTrace)),
    ),
    datasets={
        "small": lambda: failures(200),
        "medium": lambda: failures(2_000),
        "large": lambda: failures(8_000),
    },
    equivalent=lambda a, b: a.outcomes == b.outcomes,
    observe=lambda traced: {
        "attempts_joined_to_request": round(traced.joined_share, 2),
        "queue_wait_spans": traced.wait_spans,
    },
    time_is_secondary=True,
    notes="the added time is the cost of one identity and one span per attempt",
)
