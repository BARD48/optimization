"""Look up a few rows of a table without loading it."""

from __future__ import annotations

import tempfile
import tracemalloc
from pathlib import Path

from experiments.memory.mapped_table import MappedTable, write_table
from experiments.memory.mapped_table.baseline import LoadedTable


def main() -> None:
    wanted = [7, 19_000, 7]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder, "squares.table")
        count = write_table(path, ([n, n * 0.5, n * n] for n in range(20_000)), columns=3)
        print(f"{count:,} rows, {path.stat().st_size:,} bytes in the file")

        tracemalloc.start()
        loaded = LoadedTable(path).rows(wanted)
        print(f"loaded: peak {tracemalloc.get_traced_memory()[1]:>9,} bytes")
        tracemalloc.stop()

        tracemalloc.start()
        with MappedTable(path) as table:
            mapped = table.rows(wanted)
        print(f"mapped: peak {tracemalloc.get_traced_memory()[1]:>9,} bytes")
        tracemalloc.stop()
    print("same rows:", loaded == mapped, mapped)


if __name__ == "__main__":
    main()
