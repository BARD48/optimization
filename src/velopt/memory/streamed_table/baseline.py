"""The usual way: read the table, convert it into a new one, join the output, write it."""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from velopt.memory.streamed_table.optimized import Row, RowError, TextWriter


def transform_rows(
    source: Iterable[str],
    target: TextWriter,
    types: Mapping[str, Callable[[str], Any]],
    change: Callable[[Row], Row | None] | None = None,
) -> int:
    table = list(csv.reader(source, strict=True))
    if not table:
        return 0
    header, rows = table[0], table[1:]
    typed = []
    for number, row in enumerate(rows, 2):
        if not any(row):
            continue
        if len(row) != len(header):
            raise RowError(number, f"it has {len(row)} cells, the header {len(header)}")
        try:
            typed.append(
                [
                    (types[name](text) if text else None) if name in types else text
                    for name, text in zip(header, row, strict=True)
                ]
            )
        except (ValueError, ArithmeticError) as error:
            raise RowError(number, str(error)) from error
    changed = [change(row) if change else row for row in typed]
    kept = [row for row in changed if row is not None]
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(kept)
    target.write(output.getvalue())
    return len(kept)
