# Facts from the writer

`documents.carry_facts`

## Problem

A step writes a file, and the next one opens it again to find out how many rows it has, how large
it is and what its checksum is. Everything is read and parsed a second time to learn what the
writer knew when it finished.

## When to use it

- Exports, reports and conversions whose result is described in a database, a log or an answer.
- The checksum is stored to notice later changes or to avoid sending the same file twice.

## Approach

Count while writing and return the facts together with the path.

## Baseline implementation

[baseline.py](baseline.py) writes a CSV file, reads it again to count the rows, and once more for
the checksum.

## Optimized implementation

[optimized.py](optimized.py): `write_rows` turns the rows into text in batches. Each batch goes to
the file and into the checksum, and is counted. The result, a `WriteResult`, holds path, rows, size
and SHA-256. The file is written under another name and renamed at the end, so the facts are never
those of half a file. `is_unchanged` tells later whether the file is still the one described.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.documents import is_unchanged, write_rows

with tempfile.TemporaryDirectory() as folder:
    result = write_rows(Path(folder) / "people.csv", ["id", "name"], [(1, "Ada"), (2, "Alan")])
    print(result.rows, result.size, is_unchanged(result))
```

The same idea fits every format your program writes: pages of a PDF, sheets of a workbook, entries
of an archive.

## Benchmark

```bash
velopt bench documents.carry_facts --quick
```

The same rows are written both ways into a temporary folder. Rows, size and checksum must be equal,
and equal checksums mean equal files.

## Time complexity

O(output) once. The baseline goes through the output three times: writing, counting, hashing.

## Space complexity

O(batch) rows as text. The baseline, as written here, reads the whole file for the checksum.

## Trade-offs

- The checksum costs time even if nobody uses it. Leave it out where it is not needed.
- The facts say what was written, not that the disk kept it. If that is the question, `is_unchanged`
  reads the file, and the reading is then worth its price.

## Limitations

- Lines end with `\r\n`, the usual form for CSV. With another line end, some Python versions leave a
  lone line break inside a cell unquoted, and the file then reads back with more rows.
- The facts are those of the moment of writing. Whoever changes the file afterwards does not update
  them; ask `is_unchanged` when it matters.
- If producing the rows or writing fails, the error is raised, the unfinished `.part` file is
  removed and an earlier file of that name stays. The rename does not force the data to the disk; a
  power failure can still lose it.
- Two writers must not use the same path at the same time.
- `ValueError` for a batch below 1; `OSError` for a folder that does not exist or a full disk.

## Tests

`tests/documents/carry_facts` compares the facts with reading the file again for cells with commas,
quotes, line breaks, empty rows and letters of many scripts, for every batch size around the number
of rows; and covers later changes of any kind, failing rows, existing files and a lazy source.
