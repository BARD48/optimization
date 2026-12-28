# Many updates in one statement

`database.bulk_update`

## Problem

A job has new values for a thousand rows, different ones for each. It sends a thousand `UPDATE`
statements, and with a database server in between it waits a thousand times for an answer that only
says "one row changed".

## When to use it

- Many rows get values that were computed in the program, so no single expression describes them.
- Each statement has a price: a network, a proxy, a log, a statement counter.

## Approach

Send the keys and the new values as one list, treat that list as a table, and let one `UPDATE` join
it with the real table on the key.

## Baseline implementation

[baseline.py](baseline.py) runs one prepared `UPDATE` per row inside one transaction. It is not the
even slower version with a commit per row; see `database.batch_insert` for that.

## Optimized implementation

[optimized.py](optimized.py) runs `UPDATE t SET ... FROM (VALUES ...) AS new WHERE t.key = ...` for
batches of rows.

1. The batches respect the connection's limit on parameters, and all of them are one transaction.
2. The statement returns the keys it updated. If some are lacking, a second one asks which keys of
   the batch do not exist.
3. A key that occurs twice is refused. The join would pick one of the two without saying which.

## Usage

```python
import sqlite3

from velopt.database import update_many

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE product (id INTEGER PRIMARY KEY, price INTEGER, note TEXT)")
connection.execute("INSERT INTO product VALUES (1, 10, ''), (2, 20, ''), (3, 30, '')")
connection.commit()

done = update_many(
    connection, "product", "id", ["price", "note"], [(1, 11, "up"), (3, 29, "down"), (9, 5, "?")]
)
print(done.updated, done.missing)  # 2 [9]
connection.close()
```

PostgreSQL takes one array per column, so the text of the statement never changes, however many
rows there are:

```sql
UPDATE product SET price = new.price, note = new.note
FROM unnest(%s::bigint[], %s::int[], %s::text[]) AS new (id, price, note)
WHERE product.id = new.id
RETURNING product.id
```

## Benchmark

```bash
velopt bench database.bulk_update --quick
```

A quarter of a table gets new values. Row count, missing keys and checksums of the table must be
equal. `statements` is what matters.

## Time complexity

O(n log table size) both ways. The number of statements falls from n to n / 200.

## Space complexity

O(rows of a batch) for the parameters, and the set of keys to find repeated ones.

## Trade-offs

- **With SQLite there is little or no time to win.** It runs inside the process, and a single
  prepared `UPDATE` costs about as much as one line of a list. The gain is the round trips to a
  server, and SQLite has none.
- If the new values follow from the old ones (`price * 1.1`), one plain `UPDATE` beats both.
- A large statement holds its row locks from the first to the last row. Smaller transactions may be
  kinder to other writers.
- Combine it with `database.skip_noop_update` if many of the new values are the old ones.

## Limitations

- The key must be unique in the table. If two rows have it, or two keys of the input mean the same
  row (`7` and `"7"` for a number column), `ValueError` is raised and nothing is changed.
- The key column itself cannot be updated.
- Values must be types that SQLite takes as parameters; keys must be hashable.
- SQLite 3.35 or newer, for `UPDATE ... FROM` and `RETURNING`.
- A connection belongs to one thread at a time. Do not write to the table from the generator.

## Tests

`tests/database/bulk_update` compares the table with one updated row by row, for random rows of all
types; checks missing and repeated keys, keys that only the database takes for equal, batches at the
limit of parameters, and that every error, one of the generator included, changes nothing.
