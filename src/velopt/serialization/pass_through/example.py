"""A small gateway: look at a request, then send it on."""

from __future__ import annotations

import json
import time
from typing import Any

from velopt.bench.data import records
from velopt.serialization.pass_through import baseline, forward_body


def check(document: dict[str, Any]) -> None:
    if document.get("mode") not in {"read", "list"}:
        raise ValueError(f"mode {document.get('mode')!r} is not allowed")


def main() -> None:
    body = json.dumps({"mode": "read", "rows": records(1500)}, ensure_ascii=False).encode()
    start = time.perf_counter()
    baseline.forward_body(body, check=check)
    middle = time.perf_counter()
    sent = forward_body(body, check=check)
    end = time.perf_counter()
    print(f"body: {len(body):,} bytes")
    print(f"decode and encode:  {(middle - start) * 1000:6.1f} ms")
    print(f"decode and forward: {(end - middle) * 1000:6.1f} ms, same bytes: {sent is body}")
    for limit in (b'{ "limit": 5 }', b'{ "limit": 9, "a": 1 }'):
        print(f"limit must be 5:   {limit!r} is sent as {forward_body(limit, {'limit': 5})!r}")
    twice = b'{"mode": "delete", "mode": "read"}'
    print(f"a repeated name:   {twice!r}")
    print(f"  is sent as       {forward_body(twice, check=check)!r}")
    try:
        forward_body(b'{"mode": "delete"}', check=check)
    except ValueError as error:
        print(f"refused: {error}")


if __name__ == "__main__":
    main()
