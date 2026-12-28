"""A simulated server that is ten times slower from the sixth execution on."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from velopt.measurement.aged_session_check import aged_vs_fresh


class SimulatedServer:
    """A clock that moves only when a statement runs; sessions age by executions."""

    def __init__(self, slow_from: int | None = 6) -> None:
        self.now = 0.0
        self.slow_from = slow_from

    def clock(self) -> float:
        return self.now

    @contextmanager
    def session(self) -> Iterator[list[int]]:
        yield [0]

    def run(self, session: list[int]) -> None:
        session[0] += 1
        slow = self.slow_from is not None and session[0] >= self.slow_from
        self.now += 0.020 if slow else 0.002


def main() -> None:
    server = SimulatedServer()
    report = aged_vs_fresh(server.session, server.run, repetitions=12, clock=server.clock)
    print(f"fresh sessions: {report.fresh_median * 1000:.0f} ms")
    print("one session:   ", " ".join(f"{s * 1000:.0f}" for s in report.aged), "ms")
    print(f"changed at repetition {report.changed_at}")
    print("fresh figure usable as a baseline:", report.usable_as_baseline)


if __name__ == "__main__":
    main()
