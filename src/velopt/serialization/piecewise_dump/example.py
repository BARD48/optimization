"""Export rows from a generator and compare the peak of memory."""

from __future__ import annotations

import tempfile
import tracemalloc
from collections.abc import Iterator
from pathlib import Path

from velopt.serialization.piecewise_dump import baseline, write_json_array


def rows(count: int, broken: int = -1) -> Iterator[dict[str, object]]:
    for number in range(count):
        if number == broken:
            raise RuntimeError("the source broke off")
        yield {"id": number, "name": f"row {number}", "text": "some words " * 5}


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        files = []
        for name, write in (
            ("all at once", baseline.write_json_array),
            ("in pieces", write_json_array),
        ):
            path = Path(folder, f"{name}.json")
            tracemalloc.start()
            size = write(path, rows(20_000))
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            files.append(path.read_bytes())
            print(f"{name:12} {size:,} bytes written, peak {peak / 1e6:5.1f} MB")
        print(f"same file: {files[0] == files[1]}")

        path = Path(folder, "in pieces.json")
        try:
            write_json_array(path, rows(5_000, broken=3_000))
        except RuntimeError as error:
            print(f"{error}: the old file is unchanged: {path.read_bytes() == files[1]}")
        print(f"files left: {sorted(entry.name for entry in Path(folder).iterdir())}")


if __name__ == "__main__":
    main()
