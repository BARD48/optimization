"""Totals against marks on a small service that crashes, retries and answers too early."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from velopt.bench import Suite, Variant
from velopt.measurement.marked_requests import baseline, optimized
from velopt.measurement.marked_requests.optimized import MarkedRun, Told

Request = dict[str, str]


@dataclass
class Service:
    """Asks a model and stores the answer. The faults hit every ``every``-th request, once:

    ``after_effect`` breaks the connection when the work is done, before the answer;
    ``early_answer`` says "accepted" and loses the work. ``deduplicate`` remembers request ids.
    """

    model: MarkedRun | None = None
    after_effect: bool = False
    early_answer: bool = False
    deduplicate: bool = False
    every: int = 10
    rows: list[Request] = field(default_factory=list)
    calls: int = 0
    done: set[str] = field(default_factory=set)
    broken: set[str] = field(default_factory=set)

    def handle(self, request: Request) -> None:
        number = int(request["id"])
        if self.early_answer and number % self.every == self.every // 2:
            return
        if not (self.deduplicate and request["id"] in self.done):
            self.calls += 1
            if self.model is not None:
                self.model.downstream(request["note"], "model")
            self.rows.append({"id": request["id"], "note": request["note"]})
            self.done.add(request["id"])
        if self.after_effect and number % self.every == 0 and request["id"] not in self.broken:
            self.broken.add(request["id"])
            raise ConnectionError("the server was restarted")


def send(service: Service, number: int, note: str, *, attempts: int = 2) -> Told:
    """A client that tries again when the connection breaks."""
    for _ in range(attempts):
        try:
            service.handle({"id": str(number), "note": note})
            return "accepted"
        except ConnectionError:
            continue
    return "unknown"


@dataclass(frozen=True)
class Found:
    accepted: int
    wrong: int
    alarm: bool


def _by_totals(requests: int) -> Found:
    service = Service(after_effect=True, early_answer=True)
    accepted = sum(send(service, n, "") == "accepted" for n in range(requests))
    agree = baseline.totals_agree(accepted, service.calls, len(service.rows))
    return Found(accepted, 0, not agree)


def _by_marks(requests: int) -> Found:
    run = MarkedRun()
    service = Service(run, after_effect=True, early_answer=True)
    accepted = 0
    for number in range(requests):
        mark = run.mark()
        answer = send(service, number, mark)
        run.told(mark, answer)
        accepted += answer == "accepted"
    run.stored(service.rows)
    report = run.report(calls={"model": 1})
    return Found(accepted, len(report.deviations), not report.clean)


def _facts(found: Found) -> Mapping[str, float]:
    return {"requests_found_wrong": found.wrong, "alarm": float(found.alarm)}


SUITE = Suite(
    technique="measurement.marked_requests",
    variants=(Variant("totals", _by_totals), Variant("marks", _by_marks)),
    datasets={"small": lambda: 100, "medium": lambda: 1000, "large": lambda: 10_000},
    equivalent=lambda a, b: a.accepted == b.accepted,
    observe=_facts,
    time_is_secondary=True,
    notes="one request in ten runs twice and one in ten not at all, so the totals agree",
)


def optimized_report(requests: int, **faults: Any) -> optimized.MarkReport:
    """A whole drill, for the example and the tests."""
    run = MarkedRun()
    service = Service(run, **faults)
    for number in range(requests):
        mark = run.mark()
        run.told(mark, send(service, number, mark))
    run.stored(service.rows)
    return run.report(calls={"model": 1})
