"""One child, several jobs, and what happens when a job misbehaves."""

from __future__ import annotations

import time

from velopt.concurrency.warm_child import WarmWorker, WorkerError


def main() -> None:
    with WarmWorker("velopt.concurrency.warm_child.jobs:misbehave", timeout=20) as worker:
        for number in range(3):
            started = time.perf_counter()
            worker.call()
            taken = (time.perf_counter() - started) * 1000
            print(f"job {number}: {taken:6.1f} ms, children started so far: {worker.started}")
        for order, limit in (("raise", None), ("crash", None), ("hang", 0.3)):
            try:
                worker.call(order, timeout=limit)
            except WorkerError as error:
                print(f"told to {order}: {type(error).__name__}: {error}")
            same = worker.call(data=b"fine").data == b"fine"
            print(f"    next job works: {same}, children started so far: {worker.started}")


if __name__ == "__main__":
    main()
