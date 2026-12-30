# Digests of key ranges

`database.rows_digest`

## Problem

Is the copy of a large table still equal to the original? Fetching both and comparing them moves
every row over the network, to learn in most cases that nothing differs. A row count is cheap and
proves next to nothing.

## When to use it

- Two copies of a table live in different places: a replica, a backup, a table after a move.
- They are expected to be equal or nearly so.
- Both sides can compute, and what lies between them is slow or expensive.

## Approach

Let each side make a digest for every row and combine the digests of a range of keys into one. Send
only these. Where the digests of a range differ, send its keys and row digests, and compare those.

## Baseline implementation

[baseline.py](baseline.py) fetches all rows of both sides and compares them with their types.

## Optimized implementation

[optimized.py](optimized.py):

1. Every n-th key of the left table cuts both tables into the same ranges. The first and the last
   range are open, so rows beyond the known keys, and rows without a key, are covered too.
2. An aggregate function adds up the digests of the rows of a range. Each value goes into its row's
   digest with its type and length, so `1`, `1.0`, `"1"` and NULL are four different things, and
   `("ab", "c")` is not `("a", "bc")`.
3. The sum does not depend on the order of the rows. Equal rows count as often as they occur.
4. For a range that differs, the keys and row digests of both sides are fetched and compared.

With SQLite the functions run inside your process. On two real servers, run `table_digest` next to
each of them and send the results, or write the digest in SQL.

## Usage

```python
import sqlite3

from velopt.database import compare_tables

copies = [sqlite3.connect(":memory:") for _ in range(2)]
for connection in copies:
    connection.execute("CREATE TABLE item (id INTEGER PRIMARY KEY, name TEXT)")
    connection.executemany(
        "INSERT INTO item VALUES (?, ?)", ((n, f"item {n}") for n in range(5000))
    )
copies[1].execute("UPDATE item SET name = 'other' WHERE id = 1234")
copies[1].execute("DELETE FROM item WHERE id = 4999")

found = compare_tables(*copies, "item", "id", ["name"], rows_per_range=100)
print(found.missing, found.extra, found.changed, found.rows_sent)
for connection in copies:
    connection.close()
```

## Benchmark

```bash
velopt bench database.rows_digest --quick
```

Two copies with one changed, one missing and one extra row. Both ways must find exactly these.
`rows_sent` is the figure that counts.

## Time complexity

O(n) on each side, as every row has to be read. What is sent is O(n / range + rows of the ranges
that differ), against O(n).

## Space complexity

One digest per range. The rows of a range that differs are held as key and digest.

## Trade-offs

- **It costs more CPU than fetching**: every row is encoded and hashed. When both copies are on one
  machine, as in the benchmark, fetching them is faster.
- If differences are spread over all ranges, everything is fetched in the end. Then smaller ranges
  help, down to the point where the digests themselves are the load.
- To find *when* rows changed, a version column on the row is the better tool.

## Limitations

- An index on the key is assumed. Without one, every range is a full scan.
- Both sides must encode in the same way. With two kinds of database, times, decimals and text in
  different normal forms are the hard part; cast them to one form first.
- The digests detect accidents, not an attacker: sums of hashes can be forged by somebody who can
  choose rows.
- The two copies are read at two moments. Rows written in between show up as differences; compare
  those keys again.
- At most as many columns as SQLite allows arguments of a function, 100 or more.
- Errors: `ValueError` for bad names or sizes, `sqlite3.Error` from the databases. The functions
  register helpers with a name starting with `velopt_` on the connections. One thread per
  connection.

## Tests

`tests/database/rows_digest` changes one value, type, key or row at a time and expects exactly that
finding; compares random pairs of tables with the baseline for many range sizes; and covers missing
keys, repeated rows, empty sides, and writes by others during the comparison.
