"""Write a table, use its facts, and notice a later change."""

from __future__ import annotations

import csv
import tempfile
from pathlib import Path

from velopt.documents.carry_facts import is_unchanged, write_rows


def main() -> None:
    rows = [(1, "plain"), (2, "with, comma"), (3, "two\nlines"), (4, 'a "quote"')]
    with tempfile.TemporaryDirectory() as folder:
        result = write_rows(Path(folder) / "table.csv", ("id", "note"), rows)
        print(f"written: {result.rows} rows, {result.size} bytes, sha256 {result.sha256[:12]}")
        with result.path.open(encoding="utf-8", newline="") as file:
            print("counted again by a reader:", sum(1 for _ in csv.reader(file)) - 1, "rows")
        print("unchanged:", is_unchanged(result))
        data = result.path.read_bytes()
        result.path.write_bytes(data.replace(b"plain", b"Plain"))
        print("unchanged after an edit of the same length:", is_unchanged(result))


if __name__ == "__main__":
    main()
