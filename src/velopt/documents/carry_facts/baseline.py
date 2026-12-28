"""The usual way: write the file, then open it again to find out what is in it."""

from __future__ import annotations

import csv
import hashlib
from collections.abc import Iterable, Sequence
from pathlib import Path

from velopt.documents.carry_facts.optimized import WriteResult


def write_rows(
    path: str | Path, header: Sequence[str], rows: Iterable[Sequence[object]]
) -> WriteResult:
    """Count the rows by parsing the file, and hash it in a second reading."""
    path = Path(path)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)
    with path.open(encoding="utf-8", newline="") as file:
        count = sum(1 for _ in csv.reader(file)) - 1
    data = path.read_bytes()
    return WriteResult(path, count, len(data), hashlib.sha256(data).hexdigest())
