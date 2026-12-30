"""A worker dies with a job in its hands, and another one finishes it."""

from __future__ import annotations

import tempfile
from pathlib import Path

from velopt.reliability.leased_jobs import JobStore, LeaseLost


def main() -> None:
    now = [0.0]  # a clock that this example moves by hand
    with (
        tempfile.TemporaryDirectory() as folder,
        JobStore(Path(folder) / "jobs.db", lease=60, clock=lambda: now[0]) as store,
    ):
        number = store.put({"file": "report.pdf"})
        first = store.take()
        assert first is not None
        print(f"worker 1 takes job {first.id}: {first.payload}")
        print(f"nothing is left for worker 2: {store.take()}")

        now[0] += 61
        print("worker 1 is silent for a minute")
        second = store.take()
        assert second is not None
        print(f"worker 2 takes job {second.id}, stalls so far: {second.stalls}")
        try:
            store.finish(first, "too late")
        except LeaseLost as refusal:
            print(f"worker 1 comes back and is refused: {refusal}")
        store.finish(second, "converted")
        print(store.status(number))


if __name__ == "__main__":
    main()
