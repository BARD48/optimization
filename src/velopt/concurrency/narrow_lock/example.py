"""One thread computes a slow value; another asks for a value that is already there."""

from __future__ import annotations

import threading
import time

from velopt.concurrency.narrow_lock import KeyedStore, baseline


def wait_for_a_known_value(store: KeyedStore[str, str] | baseline.KeyedStore[str, str]) -> float:
    store.get("known", str.upper)
    begun = threading.Event()

    def slow(key: str) -> str:
        begun.set()
        time.sleep(0.1)
        return key.upper()

    other = threading.Thread(target=store.get, args=("slow", slow))
    other.start()
    begun.wait()
    start = time.perf_counter()
    store.get("known", str.upper)
    waited = time.perf_counter() - start
    other.join()
    return waited


def main() -> None:
    print("asking for a known value while another thread computes for 100 ms:")
    print(f"  lock around the work:  {wait_for_a_known_value(baseline.KeyedStore()) * 1e3:8.3f} ms")
    print(f"  lock around the table: {wait_for_a_known_value(KeyedStore()) * 1e3:8.3f} ms")

    store: KeyedStore[str, list[str]] = KeyedStore()
    together = threading.Barrier(4)

    def compute(key: str) -> list[str]:
        together.wait()  # all four are computing now
        return [key]

    seen: list[list[str]] = []
    threads = [
        threading.Thread(target=lambda: seen.append(store.get("same", compute))) for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    same = all(value is seen[0] for value in seen)
    print(f"4 callers missed the same key: {store.dropped} values dropped, one object: {same}")


if __name__ == "__main__":
    main()
