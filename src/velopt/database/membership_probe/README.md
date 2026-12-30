# Ask per candidate, not for all rights

`database.membership_probe`

## Problem

A search has a ranking and must show the ten best hits the reader may see. The program loads the
keys of all documents the reader has access to, builds a set, and filters. For somebody with access
to nearly everything, that is a huge set for ten hits, on every search.

## When to use it

- Few rows are wanted from a list that is already ranked.
- The reader may see a good part of the candidates, so that enough hits are found soon.
- The table of rights has an index by reader and item.

## Approach

Walk the ranking from the top, look up each candidate's right by key, and stop when enough are
found.

## Baseline implementation

[baseline.py](baseline.py) selects all granted keys into a set and filters the ranking with it.

## Optimized implementation

[optimized.py](optimized.py) runs one small prepared query for each candidate and stops at `limit`.
The ranking may be a generator: later pages of a search are then never requested if they are not
needed.

## Usage

```python
import sqlite3

from velopt.database import visible_top

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE grants (reader TEXT, item INTEGER, PRIMARY KEY (reader, item))")
connection.executemany("INSERT INTO grants VALUES ('ada', ?)", [(n,) for n in range(0, 100, 2)])

ranking = [7, 4, 9, 12, 2, 5]
print(
    visible_top(
        connection,
        ranking,
        "grants",
        reader_column="reader",
        item_column="item",
        reader="ada",
        limit=2,
    )
)
connection.close()
```

## Benchmark

```bash
velopt bench database.membership_probe --quick
```

Ten hits for a reader who may see three quarters of the documents. `vm_steps` counts the
instructions the database executed.

## Time complexity

O(candidates looked at × log rights). With a visible share of p, about `limit / p` candidates are
looked at. The baseline reads O(all rights of the reader).

## Space complexity

O(`limit`), against a set of all rights.

## Trade-offs

- **When most candidates are hidden, the set wins.** Then the whole ranking is walked, one lookup
  for each candidate, while the reader's few rights fit in a small set. The example shows it. If
  both kinds of readers are common, count the rights up to a small cap first
  (`database.limit_plus_one`) and choose.
- One query per candidate is cheap inside the process. With a server each one is a round trip: send
  the candidates in blocks, `item = ANY(...)`, a few times `limit` each, and keep the order in the
  program.
- If the ranking itself comes from the same database, one statement with `EXISTS`, `ORDER BY` and
  `LIMIT` does the same walk without returning in between.

## Limitations

- Without a fitting index each lookup reads the table of rights.
- The rights are read one after another. A right that is taken away during the walk may or may not
  be seen; use a transaction for one fixed state.
- Keys are compared by the database, so `"5"` finds a `5` in an `INTEGER` column; a set in Python
  would not.
- A key that occurs twice in the ranking comes twice in the result.
- Bad names or a negative limit raise `ValueError`. An error raised by the ranking passes through.

## Tests

`tests/database/membership_probe` compares with the set for random rankings, rights and limits;
counts lookups and the candidates taken from a generator; covers repeated keys, `None`, limits of 0
and beyond the list; and shows with counted work which side wins for many and for few rights.
