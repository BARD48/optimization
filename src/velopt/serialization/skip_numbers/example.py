"""List the names and texts of a document that is mostly numbers."""

from __future__ import annotations

import json
import time

from velopt.bench.data import vectors
from velopt.serialization.skip_numbers import baseline, loads_without_numbers


def main() -> None:
    series = [
        {"name": f"sensor {number}", "unit": "mm", "samples": samples}
        for number, samples in enumerate(vectors(40, 800))
    ]
    document = json.dumps({"series": series, "complete": True})
    start = time.perf_counter()
    usual = baseline.loads_without_numbers(document)
    middle = time.perf_counter()
    structure = loads_without_numbers(document)
    end = time.perf_counter()
    print(f"document: {len(document):,} characters")
    print(f"with numbers:    {(middle - start) * 1000:6.1f} ms")
    print(f"without numbers: {(end - middle) * 1000:6.1f} ms")
    names = [entry["name"] for entry in structure["series"]]
    print(f"names: {', '.join(names[:3])}, ... ({len(names)} in all)")
    print(f"same names: {names == [entry['name'] for entry in usual['series']]}")
    first = structure["series"][0]["samples"]
    print(f"samples of the first: {len(first)} placeholders such as {first[0]}")


if __name__ == "__main__":
    main()
