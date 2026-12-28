# Index the child side of foreign keys

`database.foreign_key_index`

## Problem

A foreign key needs a unique index on the parent's side, and the database insists on it. Nobody
insists on an index for the column that refers to it. Without one, deleting a parent, or changing
its key, reads the whole child table to look for children, for every single parent. So does "all
orders of this customer".

## When to use it

- The schema has foreign keys that are enforced, and parents are deleted or cascaded.
- Children are looked up by their parent.
- As a check in the tests of a project: the list of missing indexes should be empty.

## Approach

Read the schema: for each foreign key, is there an index whose first columns are the referring ones?
If not, create it.

## Baseline implementation

[baseline.py](baseline.py) deletes parents by key. The optimized way runs the same statement on a
schema that has the index.

## Optimized implementation

[optimized.py](optimized.py):

- `missing_reference_indexes` lists the gaps. It accepts an index that starts with the columns in any
  order, and the `INTEGER PRIMARY KEY`, which needs none. An index with a condition does not count.
- `ensure_reference_indexes` creates them in one transaction and returns their names.

## Usage

```python
import sqlite3

from velopt.database import ensure_reference_indexes, missing_reference_indexes

connection = sqlite3.connect(":memory:")
connection.executescript("""
    CREATE TABLE customers (id INTEGER PRIMARY KEY);
    CREATE TABLE orders (id INTEGER PRIMARY KEY, customer INTEGER REFERENCES customers (id));
""")
print(missing_reference_indexes(connection))
print(ensure_reference_indexes(connection))
print(missing_reference_indexes(connection))
connection.close()
```

## Benchmark

```bash
velopt bench database.foreign_key_index --quick
```

Twenty parents without children are deleted, one by one, with foreign keys enforced. `vm_steps`
counts the instructions the database executed.

## Time complexity

O(log children) for each deleted parent, against O(children).

## Space complexity

One index entry for each child row.

## Trade-offs

- Every insert into the child table maintains the index.
- If parents are never deleted, never change their key, and children are never looked up by parent,
  the index only costs. Read the list before you create all of it.
- A reference with very few different values, such as a status table, gives an index that is large
  and rarely chosen for reading. The delete check still uses it.

## Limitations

- SQLite enforces foreign keys only after `PRAGMA foreign_keys = ON` on each connection.
- The main database only, not attached ones. An index with another collation than the parent's
  key is counted as usable although SQLite may not use it.
- A partial index `WHERE reference IS NOT NULL` would do, but is reported as missing.
- Building an index blocks other writers until it is done.
- Errors are `sqlite3.Error`; then no index is created.
- Other databases: PostgreSQL behaves the same and does not create the index; MySQL creates it by
  itself. The query over the schema is different everywhere.

## Tests

`tests/database/foreign_key_index` covers composite keys in both orders, prefixes, partial and
unique indexes, primary keys, tables without rowid and odd names; reads the plan of the lookup;
compares deletes and cascades with and without the index, and repeats the call.
