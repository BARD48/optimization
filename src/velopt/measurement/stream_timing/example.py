"""Three simulated streams of eight seconds each, and one that its reader left."""

from __future__ import annotations

from velopt.measurement.stream_timing import StreamTimer, baseline
from velopt.measurement.stream_timing.benchmark import ManualClock, Plan, play, verdict


def _text(seconds: float | None) -> str:
    return "-" if seconds is None else f"{seconds:.2f}"


def main() -> None:
    clock = ManualClock()
    total, timer = baseline.TotalTimer(clock=clock), StreamTimer(clock=clock)
    plans = [
        Plan("steady", (0.4,) * 20),
        Plan("late start", (6.1,) + (0.1,) * 19),
        Plan("standstill", (0.1,) * 12 + (6.1,) + (0.1,) * 7),
    ]
    print("stream       total   first  longest gap  mean gap  felt as")
    for plan in plans:
        list(total.timed(play(plan, clock)))
        list(timer.timed(play(plan, clock)))
        timing = timer.completed[-1]
        print(
            f"{plan.kind:<11}{total.seconds[-1]:>7.2f}{_text(timing.first):>8}"
            f"{_text(timing.longest_gap):>13}{_text(timing.mean_gap):>10}  {verdict(timing)}"
        )
    stream = timer.timed(play(plans[0], clock))
    print(f"a reader takes {[next(stream) for _ in range(3)]} and leaves")
    stream.close()
    left = timer.unfinished[-1]
    print(f"kept apart: {left.outcome} after {left.items} items and {left.total:.2f} s")


if __name__ == "__main__":
    main()
