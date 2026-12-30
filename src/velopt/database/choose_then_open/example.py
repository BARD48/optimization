"""The newest messages of a mailbox, both ways."""

from __future__ import annotations

import time
from contextlib import closing

from velopt.database.choose_then_open import baseline, newest_with_details
from velopt.database.choose_then_open.benchmark import newest, open_mailbox


def main() -> None:
    with closing(open_mailbox(10_000)) as connection:
        results = []
        for name, function in (
            ("join, then cut", baseline.newest_with_details),
            ("cut, then join", newest_with_details),
        ):
            start = time.perf_counter()
            results.append(newest(function, connection))
            print(f"{name}: {(time.perf_counter() - start) * 1000:6.2f} ms")
        for key, sent, _, body in results[1][:3]:
            print(f"message {key}, sent {sent}, body {'missing' if body is None else body[:9]!r}")
        print(f"same rows: {results[0] == results[1]}")


if __name__ == "__main__":
    main()
