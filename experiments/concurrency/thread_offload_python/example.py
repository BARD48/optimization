"""The same computation in a loop and in threads, and how many cores they really use."""

from __future__ import annotations

import sys
from functools import partial

from experiments.concurrency.thread_offload_python import baseline, map_in_threads
from experiments.concurrency.thread_offload_python.benchmark import measured


def main() -> None:
    has_lock = getattr(sys, "_is_gil_enabled", lambda: True)()
    print(f"interpreter lock: {'yes' if has_lock else 'no'}")
    numbers = range(1, 12_000)
    loop = measured(baseline.map_in_a_loop, numbers)
    threads = measured(partial(map_in_threads, workers=4), numbers)
    print(f"loop:      {loop.cores_used:.1f} cores at work")
    print(f"4 threads: {threads.cores_used:.1f} cores at work")
    print(f"same result: {loop.steps == threads.steps}")


if __name__ == "__main__":
    main()
