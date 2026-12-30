"""Four steps of 100 ms each, for a caller who waits 250 ms."""

from __future__ import annotations

import time

from velopt.concurrency.shared_deadline import Deadline, DeadlineExceeded, baseline


def step(timeout: float) -> str:
    """Stands for a query that takes 100 ms and respects its timeout."""
    time.sleep(min(0.1, timeout))
    if timeout < 0.1:
        raise TimeoutError
    return "done"


def main() -> None:
    patience = 0.25
    start = time.monotonic()
    results = baseline.run_steps([step] * 4, step_timeout=0.2)
    spent = time.monotonic() - start
    print(f"200 ms for each step: {len(results)} steps in {spent * 1000:.0f} ms,")
    print(f"  the caller had left {max(0, spent - patience) * 1000:.0f} ms before the answer")

    deadline, done = Deadline.after(patience), 0
    start = time.monotonic()
    try:
        for _ in range(4):
            step(deadline.timeout(0.2))
            done += 1
    except DeadlineExceeded as error:
        print(f"refused: {error}")
    except TimeoutError:
        print(f"one deadline: stopped in step {done + 1} after", end=" ")
        print(f"{(time.monotonic() - start) * 1000:.0f} ms, when the caller left")
    try:
        deadline.timeout(0.2)
    except DeadlineExceeded as error:
        print(f"the next step is not begun: {error}")


if __name__ == "__main__":
    main()
