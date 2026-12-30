# Unpack a large stored value once per row

`database.unpack_once`

## Problem

PostgreSQL keeps a long value (an array, `jsonb`, a text search vector, a text) compressed and
mostly outside the row, in a table of its own. Every operator or function that looks into it fetches
and unpacks the whole value again. A query with several conditions on the column, or a score with
one term for each query word, pays this many times for each row.

## When to use it

- Several expressions of one query read the same long column: two or more.
- The values are long enough to be compressed or moved out of the row, from about 2 kB.
- Most of the time goes into these expressions, not into finding the rows.

## Approach

Make one unpacked copy in memory for each row and let all expressions read the copy. Two things are
needed. A barrier that the planner does not remove: a lateral subquery with `OFFSET 0`, or a
`MATERIALIZED` common table expression. And an expression that really computes a new value.
Selecting the column, or casting it to its own type, only passes the pointer on.

| Kind | Copy | Does not unpack, or changes the value |
| --- | --- | --- |
| array | `CASE WHEN c IS NOT NULL THEN array_cat(c, '{}') END` | `c` alone; `c[:]` moves lower bounds; `array_cat` alone turns NULL into empty |
| jsonb | `jsonb_path_query_first(c, '$')` | `c` alone; `c \|\| '{}'` changes arrays and scalars |
| text | `c \|\| ''` | `c::text`, `c::varchar` |
| bytea | `c \|\| ''::bytea` | `c` alone |
| tsvector | `c \|\| ''::tsvector` | `c` alone |

This is the idea of `indexing.decode_once`, inside the database.

## Baseline implementation

[baseline.py](baseline.py) names the column in every expression.

## Optimized implementation

[optimized.py](optimized.py), `unpacked_query` builds the query with the lateral copy, and
`unpacked_rows` runs it. Conditions that need no copy go into `where`; they are applied before
anything is unpacked. The lateral form holds the copy of one row at a time. A materialised set
keeps all copies, unpacked, until the query ends, and writes them to temporary files beyond
`work_mem`; that is why the builder does not use it.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from velopt.database import unpacked_rows

with psycopg.connect(os.environ["VELOPT_TEST_DSN"]) as connection:
    connection.execute("CREATE TEMP TABLE doc (id int, live bool, words int[])")
    connection.execute("INSERT INTO doc VALUES (1, true, ARRAY(SELECT generate_series(1, 9000)))")
    print(
        unpacked_rows(
            connection,
            "doc",
            "id, unpacked.words[1] + unpacked.words[2]",
            copies={"words": "array"},
            where="live",
            then="%(word)s = ANY (unpacked.words)",
            params={"word": 7},
        )
    )
```

## Benchmark

```bash
velopt bench database.unpack_once --quick
```

A score of eight terms from a `jsonb` object, for a quarter of the rows. The rows must be equal;
`long_value_pages` counts the page visits in the table of long values. In the data set
`short values` nothing is stored outside the row, and there is nothing to save. It needs a server
and is skipped without one.

## Time complexity

For `r` rows that pass `where`, values of size `s` and `t` expressions: O(r × s) for unpacking
instead of O(r × t × s).

## Space complexity

One unpacked value for each copied column at a time. A sort or an aggregate above keeps what the
query selects, so select results and not the copies.

## Trade-offs

- One expression gains nothing and pays for one more step in the plan.
- Short values are not packed; the copy is then only work.
- Some functions read just a part or the size of a value: `length` of a `bytea`, or `substr` of an
  uncompressed value stored outside. A copy makes them read everything.
- The `jsonb` copy writes the object anew, which costs more than the copy of an array or a text.
- If the same values are asked for all the time, store the parts that are needed in columns of
  their own (`database.side_table`, `database.precompute_on_write`).

## Limitations

- PostgreSQL 12 or newer. That these forms unpack was observed on the server the tests run on; it
  is how the server works, not a documented promise. The tests count it, so run them after an
  upgrade.
- A condition on a copy cannot use an index on the column. Keep the condition that the index serves
  in `where`, on `<table>.<column>`.
- `text` is for `text` and `varchar`; on `char(n)` the copy loses the trailing blanks. The `jsonb`
  copy is for `jsonb`, not `json`.
- `select`, `where`, `then` and `tail` are SQL written in the program; values are placeholders.
  Bad names and kinds raise `ValueError`.
- One table. Join others in an outer query around this one.

## Tests

`tests/database/unpack_once` compares with the baseline on values with NULLs, empty, short,
multidimensional and scalar ones; counts the page visits for long values with and without the copy,
with a condition in `where`, and for the forms that do not unpack; and reads the plan to see that an
index still serves `where`.
