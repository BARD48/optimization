"""A burst of requests at a service whose thread pool is sized by the processors it sees.

The service is the one a Python runtime makes by default: four threads more than processors, at
most 32. Each request waits for something else, as most requests do, and needs hardly any processor.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from experiments.concurrency.visible_cpu_override import baseline, optimized
from velopt.bench import Suite, Variant

HOST_CPUS, CONTAINER_CPUS = 64, 2
REQUEST_SECONDS = 0.005


@dataclass(frozen=True)
class Burst:
    answers: list[int]
    threads: int
    peak_waiting: int
    longest_wait: float


def serve_burst(requests: int, environment: Mapping[str, str]) -> Burst:
    """All requests arrive at once. Counts how many wait for a thread, and for how long."""
    threads = min(32, int(environment.get("PYTHON_CPU_COUNT", HOST_CPUS)) + 4)
    changed, all_arrived = threading.Condition(), threading.Event()
    running: set[int] = set()
    waits: list[float] = []

    def handle(number: int, arrived: float) -> int:
        with changed:
            waits.append(time.perf_counter() - arrived)
            running.add(threading.get_ident())
            changed.notify_all()
        all_arrived.wait()
        time.sleep(REQUEST_SECONDS)
        return number * number

    with ThreadPoolExecutor(threads) as pool:
        futures = [pool.submit(handle, n, time.perf_counter()) for n in range(requests)]
        with changed:  # every thread has taken a request, and none has ended one yet
            changed.wait_for(lambda: len(running) == min(threads, requests), timeout=30)
        all_arrived.set()
        answers = [future.result() for future in futures]
    return Burst(answers, len(running), requests - len(running), max(waits, default=0.0))


def _serve(environment: Callable[[], dict[str, str]]) -> Callable[[int], Burst]:
    return lambda requests: serve_burst(requests, environment())


SUITE = Suite(
    technique="concurrency.visible_cpu_override",
    variants=(
        Variant("pool sized by the host", _serve(lambda: baseline.same_environment({}))),
        Variant(
            "pool sized by the container",
            _serve(lambda: optimized.override_visible_cpus(CONTAINER_CPUS, {})),
        ),
    ),
    datasets={"small": lambda: 40, "medium": lambda: 100, "large": lambda: 300},
    equivalent=lambda expected, result: expected.answers == result.answers,
    observe=lambda burst: {
        "threads": burst.threads,
        "peak_waiting": burst.peak_waiting,
        "longest_wait_ms": round(1000 * burst.longest_wait, 1),
    },
    time_is_secondary=True,
    notes="a machine with 64 processors, a container that may use 2; judge by the waiting",
)
