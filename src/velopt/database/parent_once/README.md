# Each parent once

`database.parent_once`

## Problem

Search hits, order lines or passages are shown with something from their parent: a title, a summary,
settings. A flat join puts the parent's columns on every child row. With thirty children per
parent, the same long text is read, copied and stored thirty times.

## When to use it

- Several children share a parent, and the parent's columns are not tiny.
- Parent and child data are handled together in memory.

## Approach

Send each parent one time. Query the children with their reference, query the parents these children
mention, and connect the two by key. Do both in one read transaction, so that no change can fall
between the two answers.

## Baseline implementation

[baseline.py](baseline.py) is one `LEFT JOIN` that returns the parent's columns with every child.

## Optimized implementation

[optimized.py](optimized.py) opens a read transaction, unless one is open, reads the children, reads
the parents with `key IN (SELECT reference ...)`, and builds a dictionary. Children of one parent
hold the same tuple object.

## Usage

```python
import sqlite3

from velopt.database import children_with_parents

connection = sqlite3.connect(":memory:")
connection.executescript("""
    CREATE TABLE documents (id INTEGER PRIMARY KEY, title TEXT, summary TEXT);
    CREATE TABLE passages (id INTEGER PRIMARY KEY, document INTEGER, body TEXT);
    INSERT INTO documents VALUES (1, 'first', 'a long summary');
    INSERT INTO passages (document, body) VALUES (1, 'a'), (1, 'b'), (9, 'orphan');
""")
pairs = children_with_parents(
    connection,
    "documents",
    "passages",
    key="id",
    foreign_key="document",
    parent_columns=["title", "summary"],
    child_columns=["id", "body"],
)
for child, parent in pairs:
    print(child, parent)
print(pairs[0][1] is pairs[1][1])
connection.close()
```

## Benchmark

```bash
velopt bench database.parent_once --quick
```

Thirty passages per document with a summary of some kilobytes. `parent_characters` is the parent
text that became Python strings.

## Time complexity

O(children + parents), against O(children) with the parent's columns in each step. The children's
condition is evaluated twice.

## Space complexity

O(children + parents) instead of O(children × parent width).

## Trade-offs

- With one child per parent, or parents of a few short columns, the join is simpler and as fast.
- The condition runs twice. If it is expensive, fetch the children first and ask for the parents
  by a list of keys.
- With a server this is two round trips, against one with a smaller answer. A single statement that
  returns the parents as one JSON object is an alternative there.

## Limitations

- The parent tuple is shared. Tuples cannot be changed, but a mutable object you build from it
  would be shared too.
- Reference and key are matched in Python: `1` and `"1"` differ, and collations do not count.
- `where` is evaluated over the children and becomes part of the SQL; pass values in `parameters`.
- Without an open transaction the function opens one and ends it, also after an error.
- Bad names raise `ValueError`, unknown ones `sqlite3.OperationalError`.
- One connection must not be used by several threads at once.

## Tests

`tests/database/parent_once` compares with the join on random data with orphans, NULL references
and empty tables, checks that parents are shared objects and are fetched once, that a write between
the two queries is not seen, and that no transaction is left open.
