"""One tenant sends eight jobs at once; two others have one question each."""

from __future__ import annotations

from velopt.concurrency.fair_turns import FairQueue
from velopt.concurrency.fair_turns.baseline import FifoQueue


def served(queue: FairQueue[str] | FifoQueue[str]) -> list[str]:
    for number in range(1, 7):
        queue.push(f"import-{number}", tenant="north", flow="import")
    for number in range(1, 3):
        queue.push(f"mail-{number}", tenant="north", flow="mail")
    queue.push("SOUTH", tenant="south")
    queue.push("WEST", tenant="west")
    return [queue.pop() for _ in range(len(queue))]


def main() -> None:
    fifo, fair = served(FifoQueue()), served(FairQueue())
    print("first in, first out:", " ".join(fifo))
    print("in turns:           ", " ".join(fair))
    print(f"same jobs: {sorted(fifo) == sorted(fair)}")


if __name__ == "__main__":
    main()
