"""Read a long series of samples and compare the peak of memory."""

from __future__ import annotations

import json
import random
import tracemalloc
from array import array

from velopt.serialization.splice_large_member import baseline, loads_spliced


def main() -> None:
    pick = random.Random(1)
    samples = [pick.gauss(20, 5) for _ in range(60_000)]
    document = json.dumps({"name": "sensor 7", "samples": samples, "unit": "mm"})
    print(f"document: {len(document):,} characters")
    results = []
    for label, read in (("list, then array", baseline.loads_spliced), ("in slices", loads_spliced)):
        tracemalloc.start()
        results.append(read(document, "samples"))
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        print(f"{label:17} peak {peak / 1e6:5.2f} MB")
    print(f"same result: {results[0] == results[1]}")
    packed = results[1]["samples"]
    print(f"samples: {type(packed).__name__} of {len(packed):,}, {results[1]['unit']}")
    other = loads_spliced('{"samples": [1, null]}', "samples")
    print(f"not only numbers: {other}, an array: {isinstance(other['samples'], array)}")


if __name__ == "__main__":
    main()
