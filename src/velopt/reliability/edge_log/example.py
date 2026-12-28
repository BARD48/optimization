"""A search service goes down for a while, seen by every request."""

from __future__ import annotations

from velopt.reliability.edge_log import EdgeEvent, EdgeReporter


def main() -> None:
    now = 0.0
    lines: list[EdgeEvent] = []

    def emit(event: EdgeEvent) -> None:
        lines.append(event)
        print(f"  t={now:5.1f}  {event}")

    reporter = EdgeReporter(emit, every=None, interval=30.0, clock=lambda: now)
    failures = 0
    for tick in range(1200):
        now = tick / 10
        if 20 <= now < 95:
            failures += 1
            reporter.degraded("search", "connection refused")
        else:
            reporter.recovered("search")
    print(f"{failures} failed requests, {len(lines)} log lines")
    print(f"reports accounted for: {sum(event.new for event in lines)}")


if __name__ == "__main__":
    main()
