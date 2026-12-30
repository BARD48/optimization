"""Write a table and return the facts about it that are known while writing.

After an export somebody asks: how many rows, how large, which checksum? Opening the file again to
count reads and parses everything that was in memory a moment ago. The writer has seen every row
and every byte, so it can count on the way and hand the answers over with the path.
"""

from __future__ import annotations

import csv
import hashlib
import io
import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import islice
from pathlib import Path


@dataclass(frozen=True)
class WriteResult:
    """What is true of the file as it was written."""

    path: Path
    rows: int
    size: int
    sha256: str


def write_rows(
    path: str | Path,
    header: Sequence[str],
    rows: Iterable[Sequence[object]],
    *,
    batch: int = 1000,
) -> WriteResult:
    """Write a CSV file (UTF-8, lines end with ``\\r\\n``) and return its facts.

    ``rows`` in the result counts data rows, without the header, as a CSV reader counts them: a
    cell with line breaks does not add to it. At most ``batch`` rows are held as text at a time.

    The file appears under its name only when it is complete; an existing one is then replaced. If
    ``rows`` or the writing fails, the error is raised, the unfinished file is removed and an
    existing one stays as it was. Two writers must not write to the same path at once.
    """
    if batch < 1:
        raise ValueError("batch must be at least 1")
    path = Path(path)
    unfinished = path.with_name(path.name + ".part")
    digest, count, size = hashlib.sha256(), 0, 0
    source = iter(rows)
    try:
        with unfinished.open("wb") as file:
            chosen: list[Sequence[object]] = [header]
            while chosen:
                text = io.StringIO(newline="")
                csv.writer(text).writerows(chosen)
                data = text.getvalue().encode()
                file.write(data)
                digest.update(data)
                size += len(data)
                chosen = list(islice(source, batch))
                count += len(chosen)
        os.replace(unfinished, path)
    except BaseException:
        unfinished.unlink(missing_ok=True)
        raise
    return WriteResult(path, count, size, digest.hexdigest())


def is_unchanged(result: WriteResult) -> bool:
    """Whether the file still has the bytes that were written. ``False`` if it is gone.

    A different size answers at once; otherwise the file is read once, without parsing it.
    """
    try:
        with result.path.open("rb") as file:
            if os.fstat(file.fileno()).st_size != result.size:
                return False
            return hashlib.file_digest(file, "sha256").hexdigest() == result.sha256
    except FileNotFoundError:
        return False
