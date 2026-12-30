"""A fast producer and slow workers: how much work piles up in each pool."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator

from velopt.concurrency.bounded_executor import BoundedExecutor, Busy
from velopt.concurrency.bounded_executor.baseline import PlainExecutor


def blocks(count: int) -> Iterator[bytes]:
    for number in range(count):
        yield number.to_bytes(4, "big") * 50_000


def digest(block: bytes) -> str:
    return hashlib.sha256(block).hexdigest()


def main() -> None:
    with PlainExecutor(2) as plain:
        usual = list(plain.map(digest, blocks(100)))
    with BoundedExecutor(2, max_waiting=4) as bounded:
        limited = list(bounded.map(digest, blocks(100)))
    print("100 blocks of 200,000 bytes, 2 workers")
    print(f"plain pool:   up to {plain.peak_waiting} blocks waited in memory")
    print(f"bounded pool: up to {bounded.peak_waiting} blocks waited in memory")
    print(f"same digests: {usual == limited}")

    refused = 0
    with BoundedExecutor(1, max_waiting=1, timeout=0) as strict:
        for block in blocks(20):
            try:
                strict.submit(digest, block)
            except Busy:
                refused += 1
    print(f"with timeout=0, {'some' if refused else 'none'} of 20 jobs at once were refused")


if __name__ == "__main__":
    main()
