"""Ten callers ask, seven lose patience, one of those wanted something written."""

from __future__ import annotations

from queue import Empty

from velopt.concurrency.drop_abandoned import AbandonableQueue
from velopt.concurrency.drop_abandoned.baseline import PlainQueue


def run(queue: AbandonableQueue[str] | PlainQueue[str]) -> list[str]:
    tickets = [queue.put(f"answer {number}") for number in range(9)]
    tickets.append(queue.put("save the order", keep=True))
    for ticket in tickets[3:]:  # all but the first three callers hang up
        queue.abandon(ticket)
    done = []
    while True:
        try:
            done.append(queue.get(timeout=0))
        except Empty:
            return done


def main() -> None:
    plain: PlainQueue[str] = PlainQueue(100)
    print(f"plain queue: {len(run(plain))} jobs run")
    queue: AbandonableQueue[str] = AbandonableQueue(100)
    done = run(queue)
    print(f"abandonable: {len(done)} jobs run: {', '.join(done)}")
    print(f"counted: {queue.counts}")


if __name__ == "__main__":
    main()
