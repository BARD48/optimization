"""Send a file inside a JSON document."""

from __future__ import annotations

import base64
import random
import time

from velopt.serialization.prepared_parts import Prepared, baseline, join_document


def main() -> None:
    file = random.Random(1).randbytes(6_000_000)
    content = Prepared(base64.b64encode(file))
    document = {"name": "page “1”", "parts": [{"type": "file", "data": content}], "last": True}
    start = time.perf_counter()
    usual = baseline.join_document(document)
    middle = time.perf_counter()
    joined = join_document(document)
    end = time.perf_counter()
    print(f"document: {len(joined):,} bytes, of which {len(content.data):,} are base64")
    print(f"serializer writes all: {(middle - start) * 1000:6.1f} ms")
    print(f"large member joined:   {(end - middle) * 1000:6.1f} ms")
    print(f"same bytes: {usual == joined}")
    try:
        Prepared('say "hi"')
    except ValueError as error:
        print(f"not safe to join: {error}")


if __name__ == "__main__":
    main()
