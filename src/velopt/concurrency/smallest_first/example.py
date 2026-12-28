"""One worker, one big job, and small jobs that keep coming. Time is simulated."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from velopt.concurrency.smallest_first import AgingQueue
from velopt.concurrency.smallest_first.baseline import FifoQueue, SmallestFirstQueue


def waits(make: Callable[[Callable[[], float]], Any]) -> tuple[float, float]:
    """Average wait of the small jobs, and the wait of the big one, in seconds."""
    now = 0.0
    queue = make(lambda: now)
    arrivals = [(0.0, 30.0)] + [(float(second), 1.0) for second in range(1, 120)]
    queue.push((0.0, 1.0), 1.0)  # something small is there before the big one
    small, big = [], 0.0
    while arrivals or len(queue):
        while arrivals and arrivals[0][0] <= now:
            job = arrivals.pop(0)
            queue.push(job, job[1])
        if not len(queue):
            now = arrivals[0][0]
            continue
        arrived, seconds = queue.pop()
        if seconds == 30.0:
            big = now - arrived
        else:
            small.append(now - arrived)
        now += seconds
    return sum(small) / len(small), big


def main() -> None:
    print("a job of 30 s, and one of 1 s every second")
    queues: dict[str, Callable[[Callable[[], float]], Any]] = {
        "first in, first out": lambda clock: FifoQueue(),
        "smallest first": lambda clock: SmallestFirstQueue(),
        "with 60 s of patience": lambda clock: AgingQueue(60, clock=clock),
    }
    for name, make in queues.items():
        small, big = waits(make)
        print(f"{name:22} small jobs wait {small:5.1f} s on average, the big one {big:6.1f} s")


if __name__ == "__main__":
    main()
