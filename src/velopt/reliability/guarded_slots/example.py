"""Count the free slots after work that succeeds, fails and is abandoned."""

from __future__ import annotations

import threading
from collections.abc import Iterator

from velopt.reliability.guarded_slots import LeasedStream, NotAcquired, leased


def main() -> None:
    slots = threading.Semaphore(1)

    def take() -> bool:
        return slots.acquire(blocking=False)

    def lines() -> Iterator[str]:
        yield "first"
        yield "second"

    def answer() -> LeasedStream[str]:
        with leased(take, slots.release) as lease:
            lease.add(lambda: print("  temporary file removed"))
            return lease.stream(lines())  # the lease now lives as long as the stream

    print("a client reads one line and goes away")
    response = answer()
    print(f"  got {next(response)!r}")
    try:
        answer()
    except NotAcquired as refusal:
        print(f"  a second request meanwhile: {refusal}")
    response.close()

    print("a client goes away before the first line")
    response = answer()
    del response

    print("the work fails")
    try:
        with leased(take, slots.release):
            raise ValueError("bad input")
    except ValueError as error:
        print(f"  {error}")
    print(f"the slot is free again: {take()}")


if __name__ == "__main__":
    main()
