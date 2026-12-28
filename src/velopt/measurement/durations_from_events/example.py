"""A log of two processes: a restart, a clock that steps back, an end that never came."""

from __future__ import annotations

from velopt.measurement.durations_from_events import LifeEvent, pair_events
from velopt.measurement.durations_from_events.baseline import MemoryTimer

RESTART = 4
EVENTS = [
    LifeEvent("import", "start", 100.0),
    LifeEvent("mail", "start", 101.0),
    LifeEvent("mail", "end", 103.5),
    LifeEvent("report", "start", 104.0),
    # the process is started anew here
    LifeEvent("report", "start", 110.0),
    LifeEvent("import", "end", 131.0),
    LifeEvent("index", "start", 140.0),
    LifeEvent("index", "end", 138.0),
    LifeEvent("report", "end", 150.0),
    LifeEvent("backup", "start", 151.0),
]


def main() -> None:
    timers = [MemoryTimer(), MemoryTimer()]
    for number, (key, kind, at) in enumerate(EVENTS):
        timer = timers[number >= RESTART]
        (timer.start if kind == "start" else timer.end)(key, at)
    print("timers in memory:")
    for key, seconds in timers[0].durations + timers[1].durations:
        print(f"  {key:<8}{seconds:>7.1f} s")
    print("stored events:")
    for span in pair_events(EVENTS, now=211.0):
        took = "unknown" if span.seconds is None else f"{span.seconds:.1f} s"
        print(f"  {span.key!s:<8}{took:>9}  {span.outcome}")


if __name__ == "__main__":
    main()
