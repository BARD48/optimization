# Mapped table

`memory.mapped_table`

An experiment: safe to run, but not recommended as a rule. See Trade-offs.

## Problem

A program loads a table of numbers, millions of rows, to look up a few hundred of them. Loading takes
time and memory for the whole table, in every process that does it.

## When to use it

- The table is large, does not change while it is used, and only a small part of it is read.
- Several processes on one machine use the same table.

## Approach

Leave the table in its file and map the file into memory. The operating system reads the pages that
are touched, shares them between processes and drops them when memory runs short.

## Baseline implementation

[baseline.py](baseline.py), `LoadedTable`, reads the file into one block and takes rows from it.

## Optimized implementation

[optimized.py](optimized.py):

1. `write_table` writes a header of 24 bytes and then the rows, all of the same length. The file
   appears complete or not at all.
2. `MappedTable` checks when it opens a file: its kind, the type and byte order of the numbers, and
   that its size is exactly what the header says. After that, checking the row number is enough.
3. `rows(numbers)` reads each row once, however often its number occurs, in the order of the file.
4. Rows are copies. Nothing outside refers to the mapping, so closing always works, and Windows can
   delete or replace the file afterwards.

The same holds for an input file that is on disk already: a parser that accepts a buffer can be
given a mapping of the file instead of the file read whole. The file must not be shortened while it
is parsed, and nothing may keep a view of the mapping when it is closed.

## Usage

```python
from experiments.memory.mapped_table import MappedTable, write_table

write_table("squares.table", ([n, n * n] for n in range(1000)), columns=2)

with MappedTable("squares.table") as table:
    print(len(table), table[12])
    print(table.rows([3, 999, 3]))
```

Experiments are not part of the installed package; run this from a checkout.

## Benchmark

```bash
velopt bench memory.mapped_table --quick
```

The same rows, some of them repeated, are taken from a loaded and from a mapped table, and must be
equal. One more data set reads every row. Opening or loading is part of each run.

## Time complexity

Opening is O(1), a lookup O(columns). The baseline adds O(table) for loading.

## Space complexity

Python holds only the rows that were asked for. The pages that were touched count as resident memory
of the process, although the system may take them back at any time.

## Trade-offs

Why it is not recommended:

- When most rows are read, it is slower: each lookup makes a small copy through Python, and the
  whole file is read in the end.
- The first access to each page waits for the disk, in the middle of the work, and in async code it
  stops the event loop. Loading at the start has that behind it.
- A database, or a library for arrays with mapping built in, does the same and more: searching,
  types, and calculating without a copy.
- For small tables, loading is simpler and quick enough.

## Limitations

- **The file must not be shortened or changed in place while it is mapped.** On Linux and macOS a
  program that touches a page behind the end is killed. Write a new file and replace the old one;
  open tables go on with the old one. On Windows replacing fails until they are closed.
- The byte order is that of the machine that wrote the file; on another one it is refused.
- 32 bit floats hold about seven digits. Use `double=True` if that is not enough.
- `TableError` (a `ValueError`) for a file that does not fit, `IndexError` for a row outside the
  table, also for negative numbers, `ValueError` after `close`.
- Reading from several threads is safe. Close the table after the last of them has finished.

## Tests

`tests/experiments/memory/mapped_table` compares both ways for both types, and covers damaged files,
the bounds, repeated numbers, use after closing, releasing the file, empty tables, failed writes and
threads.
