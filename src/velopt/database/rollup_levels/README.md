# Totals in two levels

`database.rollup_levels`

## Problem

A page shows the total of a large table. Every small change (one item added, one moved) is followed
by a count over all items, although nearly all of them are the same as before.

## When to use it

- A total over many items is wanted often, and changes are small.
- Items belong to parents (an order, a shelf, a folder), and each parent has a modest share of them.
- The writers can say which parents they touched.

## Approach

Store one sum per parent. After a change, recompute the sums of the touched parents from their own
items, in the same transaction. Make the total by adding up the parents.

## Baseline implementation

[baseline.py](baseline.py) runs `count(*)` and `sum(...)` over all items.

## Optimized implementation

[optimized.py](optimized.py):

1. `create_rollup` builds the table of sums, and an index on `(parent, amount)` of the items, so
   that the items of one parent are read from that index alone.
2. `touch_parents` deletes the stored row of each touched parent and writes it anew. It recomputes
   and never adds a difference, so calling it twice, or for a parent that did not change, is
   harmless.
3. `rollup_total` adds up the parents.

## Usage

```python
import sqlite3

from velopt.database import Rollup, create_rollup, rollup_total, touch_parents

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE line (id INTEGER PRIMARY KEY, invoice INTEGER, cents INTEGER)")
connection.executemany(
    "INSERT INTO line (invoice, cents) VALUES (?, ?)", [(n % 5, n) for n in range(100)]
)
lines = Rollup(items="line", parent="invoice", amount="cents", sums="invoice_sum")
create_rollup(connection, lines)

with connection:  # the change and its sums are committed together
    connection.execute("UPDATE line SET invoice = 4 WHERE id = 1")
    touch_parents(connection, lines, [0, 4])  # a move touches two parents
print(rollup_total(connection, lines))
connection.commit()
connection.close()
```

## Benchmark

```bash
velopt bench database.rollup_levels --quick
```

Ten changes, each followed by the total. All totals must be the same. `vm_steps` counts the
instructions the database executed, which grow with the rows it reads.

## Time complexity

O(items of the touched parents + number of parents) for a change and a total, against O(all items).

## Space complexity

One row per parent, and one index over all items.

## Trade-offs

- With one item per parent the second level is as long as the first and nothing is saved.
- One parent that holds most of the items makes its changes as slow as a recount.
- Every write pays for the index and the touched sums. If the total is seldom read, count it then.
- A bulk change that touches most parents is cheaper with `create_rollup` afterwards.
- For a very hot parent `database.delta_counter` avoids recomputing altogether, at the price of
  keeping small changes to fold.

## Limitations

- **The writers must name the parents.** A forgotten one stays wrong until it is touched again or
  `create_rollup` is called. A move needs the old and the new parent.
- `touch_parents` raises `sqlite3.ProgrammingError` outside a transaction: committed apart, a crash
  between the two would leave a wrong sum.
- Integers are exact; SQLite reports an overflow beyond 64 bits. Sums of floats can differ from a
  recount in the last digits, because they are added in another order.
- The parent column must compare text exactly (the default). With `COLLATE NOCASE` one parent could
  be stored twice.
- A bad name raises `ValueError`. A connection belongs to one thread at a time; writers on several
  connections take turns, as always in SQLite.

## Tests

`tests/database/rollup_levels` compares the total and every parent's sum with a full recount after
hundreds of random inserts, updates, deletes and moves, with missing parents and amounts; checks
that a rollback takes both back, that two connections agree, and that a touch does not read the
items of other parents.
