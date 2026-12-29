# Streamed table

`memory.streamed_table`

## Problem

A common import step reads a CSV file into a list, builds a second list with converted values,
filters it into a third, joins the output into one string and writes it. At its peak the process
holds the table several times, as Python objects, which are far larger than the file.

## When to use it

- Each output row depends on one input row: converting, filtering, calculating, renaming.
- Files whose size you do not control.

## Approach

Connect reader, conversion and writer with generators, so that one row at a time passes through.
Convert the cells in the row's own list instead of building a new row.

## Baseline implementation

[baseline.py](baseline.py) reads all, converts all, filters all, joins all.

## Optimized implementation

[optimized.py](optimized.py), `transform_rows`:

1. Reads a row, checks its number of cells against the header, converts the declared columns in
   place, lets your `change` function edit it, and writes it.
2. Trusts the rows and not a declared size: rows with only empty cells, which spreadsheets append
   for the size a sheet once had, are skipped.
3. Reports a bad row as `RowError` with its number and column.
4. With a path as target, writes under a temporary name in the same folder and renames at the end.
   After an error the temporary file is removed, and an older result is untouched.

## Usage

```python
import io
from velopt.memory import RowError, transform_rows


def total(row):
    row[2] = row[1] * row[2]
    return row if row[1] else None  # None leaves the row out


source = io.StringIO("item,count,price\npen,3,1.5\nink,0,7\n,,\n")
target = io.StringIO()
rows = transform_rows(source, target, {"count": int, "price": float}, total)
print(rows, target.getvalue())
```

`source` can also be a path or any iterable of lines, and `target` a path or anything with `write`.

Run the example with `velopt demo memory.streamed_table`.

## Benchmark

```bash
velopt bench memory.streamed_table --quick
```

A table is converted and filtered; the outputs must be equal byte for byte. Look at the Python
peak: it follows the table in one variant and stays flat in the other.

## Time complexity

O(cells), as for the whole table. Rows are not kept, so there is less to allocate.

## Space complexity

One row, plus the buffers of the files.

## Trade-offs

- Sorting, grouping and looking back need more than one row. Sort in a database, or keep only the
  aggregate (`memory.bounded_stream_stats`).
- An error in the last row comes after all the work. That is why a path as target is only replaced
  at the end; with an open file, the rows before the error have already been written.
- For small files the difference does not matter, and a list is easier to debug.
- Measure the consumer too. A validating model constructor may copy every row that the reader has
  just built, and if the models are then kept, the rows are not what fills the memory.

## Limitations

- An empty cell of a converted column becomes `None` and is written as an empty cell. The converter
  is not called for it.
- A table with one column cannot have empty cells: such rows count as empty and are skipped.
- `RowError.row` counts records, with the header as row 1, so a cell with line breaks does not shift
  it. After a decoding error it is the row after the last good one; the bad byte can be a little
  later.
- `ValueError`, `ArithmeticError` and, in `change`, `LookupError` become a `RowError`; other errors
  are taken for mistakes in the code and pass through unchanged.
- A new output file gets default permissions, not those of the file it replaces.
- One call works in one thread and shares nothing with others.

## Tests

`tests/memory/streamed_table` compares both outputs byte by byte, and covers quoting, line breaks in
cells, empty rows, every kind of bad row, laziness, cleaning up after errors and converting a file in
place.
