"""Log the beginning of a large payload."""

from __future__ import annotations

import time

from velopt.bench.data import records
from velopt.serialization.bounded_dump import baseline, dumps_limited


def main() -> None:
    payload = {"rows": records(20_000), "file": "A" * 5_000_000}
    start = time.perf_counter()
    usual = baseline.dumps_limited(payload, 100)
    middle = time.perf_counter()
    limited = dumps_limited(payload, 100)
    end = time.perf_counter()
    text, cut = limited
    print(f"payload: {text}{'...' if cut else ''}")
    print(f"write all, then cut: {(middle - start) * 1000:8.2f} ms")
    print(f"cut, then write:     {(end - middle) * 1000:8.2f} ms, same result: {usual == limited}")
    print(f"a small value is complete: {dumps_limited({'ok': True}, 100)}")


if __name__ == "__main__":
    main()
