# All writers in one order

`database.ordered_writes`

## Problem

Several writers insert or update batches that share some rows, each in the order of its own input.
One holds row 1 and wants row 2 while another holds row 2 and wants row 1. The server ends one of
them with a deadlock, and its whole transaction has to be done again.

## When to use it

- Concurrent batches write overlapping keys: counters, stock, last-seen times, imports of the same
  things from several sources.
- You control every program that writes these rows.

## Approach

Before a write of several rows, merge the duplicates by the conflict key with a stated rule, and
sort by that key. All writers then take the row locks in the same sequence. A later writer may
wait behind an earlier one, but the earlier one never waits for a row that the later one holds.

The order must be computed alike by all. Python sorts text by code points and a database column
may sort it by a language's rules, so text is ordered by bytes: Python's own order, and
`COLLATE "C"` in SQL with a UTF-8 database.

## Baseline implementation

[baseline.py](baseline.py) merges duplicates and writes in the order of the input.

## Optimized implementation

[optimized.py](optimized.py):

1. `in_lock_order` merges by key and sorts. It accepts only key types whose order is the same on
   both sides, and one type for each column.
2. `upsert_in_order` sends the sorted rows as one prepared `INSERT ... ON CONFLICT`, which
   psycopg pipelines, in one transaction. A multi-row `VALUES` list or `executemany` keeps the
   order given.
3. Duplicates must be merged first anyway: one `INSERT ... ON CONFLICT DO UPDATE` statement that
   meets a key twice is an error of the server.
4. `lock_in_order` is for a set-based `UPDATE ... FROM` or `DELETE`, where the plan decides which
   row comes first. It locks the rows with `SELECT ... ORDER BY key FOR NO KEY UPDATE` (or
   `FOR UPDATE`) beforehand.

## Usage

```python
from velopt.database import in_lock_order, keep_last, lock_in_order, upsert_in_order

print(in_lock_order([("b", 1), ("a", 2), ("b", 3)], merge=keep_last))  # [('a', 2), ('b', 3)]
```

With an open `psycopg` connection:

```python
upsert_in_order(connection, "stock", ["name"], ["amount"], batch, merge=keep_last)

with connection.transaction():
    lock_in_order(connection, "stock", ["name"], [(name,) for name in names])
    connection.execute("UPDATE stock SET amount = amount - 1 WHERE name = ANY(%s)", (names,))
```

## Benchmark

```bash
velopt bench database.ordered_writes --quick
```

Needs a server (`VELOPT_TEST_DSN`). Two writers, batches over shared keys, and a data set where
they share none. The tables must be equal. `deadlocks` and `batches_sent` show the repeated work.

## Time complexity

O(n log n) to sort n rows, then the writes.

## Space complexity

O(n): the batch is held once, merged.

## Trade-offs

- Sorting costs a little and buys nothing if batches never overlap.
- Ordering removes deadlocks among these writers, not waiting. Long transactions still queue.
- Input order is lost, also for serial numbers that are handed out as rows are inserted.
- Smaller batches hold fewer locks for a shorter time, but each must be a transaction of its own.

## Limitations

- **Every writer of these rows must use the same order.** One that does not can still deadlock
  with the others. Keep a retry for deadlocks (`reliability.retry_policy`).
- The order holds within one call. Two batches in one transaction can be crosswise again.
- Several tables also need one order: write them in the same sequence in every program.
- Locks that the statement takes elsewhere are not ordered: other unique indexes, parent rows of
  foreign keys, rows that triggers write.
- All writers give a key column the same Python type: numbers as text sort otherwise.
  `lock_in_order` cannot order an enum column by text keys; the server refuses the statement.
- Keys are compared exactly. A column with a case-insensitive collation takes two such keys for
  one; bring them to one form first. A `uuid` column wants `UUID` values, not text.
- `COLLATE "C"` equals Python's order in a UTF-8 database.
- Do not change key columns while others order by them.

## Tests

`tests/database/ordered_writes` checks merging and order against a plain model, refused keys, the
text of the statements and the calls made, without a server. With one it brings two connections
into a crosswise deadlock step by step, takes the same steps in one order to the end, compares
the database's order with Python's, and runs two writers over reversed batches.
