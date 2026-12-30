"""Eight callers share two slow connections. Is the time spent in connecting or in waiting?"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from velopt.measurement.wait_histogram import InstrumentedPool


def connect() -> threading.Lock:
    time.sleep(0.05)
    return threading.Lock()


def main() -> None:
    pool = InstrumentedPool(connect, size=2)

    def query(number: int) -> int:
        with pool.member():
            time.sleep(0.03)
        return number

    with ThreadPoolExecutor(8) as callers:
        list(callers.map(query, range(16)))
    waits, creations = pool.waits.summary(), pool.creations.summary()
    print(f"{creations.count} connections made, {creations.total:.2f} s altogether")
    print(f"{waits.count} acquisitions waited {waits.total:.2f} s, the longest {waits.longest:.2f}")
    for bound, count in waits.buckets:
        if count:
            print(f"  up to {bound:g} s: {count}")


if __name__ == "__main__":
    main()
