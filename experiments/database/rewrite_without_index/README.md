# A rewritten statement without its index

`database.rewrite_without_index`

An experiment: the results are right, but it is not recommended. See Trade-offs.

## Problem

A statement is slow, and a better form of it is known, for example one count per question instead of
one pass with conditional counts. The new form needs indexes. Indexes cost space and time on every
write, or have to wait for a quiet hour, so the statement is changed first and alone.

## When to use it

Not as a lasting state. The check `whole_table_reads` is useful before any such change: it tells
whether the indexes that the new form relies on are there and are used.

## Approach

Measure all four combinations: the old and the new statement, each without and with the indexes.

## Baseline implementation

[baseline.py](baseline.py) is the old form: one pass, and every condition is tried on every row.

## Optimized implementation

[optimized.py](optimized.py):

- `count_each` is the new form, a count of its own for every condition, all in one statement.
- `whole_table_reads` asks SQLite for the plan of that statement and returns how many of the counts
  would read the whole table. One pass needs one such read.

## Usage

```python
import sqlite3

from experiments.database.rewrite_without_index import count_each, whole_table_reads

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE cases (state TEXT, owner TEXT)")
connection.executemany("INSERT INTO cases VALUES (?, ?)", [("open", None), ("closed", "ada")])

questions = {"open": "state = 'open'", "unassigned": "owner IS NULL"}
print(count_each(connection, "cases", questions))
print(whole_table_reads(connection, "cases", questions))
connection.execute("CREATE INDEX cases_state ON cases (state)")
connection.execute("CREATE INDEX cases_owner ON cases (owner)")
print(whole_table_reads(connection, "cases", questions))
connection.close()
```

Experiments are not part of the installed package; run this from a checkout.

## Benchmark

```bash
velopt bench database.rewrite_without_index --quick
```

Four variants answer the same four questions over the same rows. `rows_opened` is the number of
complete reads in the plan times the rows of the table.

## Time complexity

For n rows and c conditions: one pass reads n rows once and tries c conditions on each. A count each
without indexes reads n rows c times. With indexes it reads only the matching index entries.

## Space complexity

O(1) for both statements, and O(n) for each index.

## Trade-offs

Why it is not recommended:

- The new form alone reads the table once for each question, where the old form read it once.
- The indexes alone do not help the old form either: it still has to open every row.
- So measuring one change at a time leads to a wrong answer here. Both steps look useless or harmful
  alone, and only the pair is an improvement. Judge a rewrite and its index together, and put them
  into use together: first the index, then the statement.
- If the indexes are not wanted, keep the one pass.

The recommended pair is `database.split_counts`.

## Limitations

- `whole_table_reads` reads the text of `EXPLAIN QUERY PLAN`, which SQLite does not promise to keep.
- It counts complete reads of the table, not of an index. A condition that matches most rows still
  walks most of its index.
- Conditions become part of the SQL; pass values as parameters. A bad table name raises
  `ValueError`.
- Other databases: the lesson is the same, the check is not. Use `EXPLAIN` of that database, with
  realistic data, because the planner decides by statistics.

## Tests

`tests/experiments/database/rewrite_without_index` compares both forms on random rows with NULLs and
on an empty table, with and without indexes; checks that the new form alone reads the table more
often than one pass, that indexes alone change nothing for the old form, and that the pair takes far
fewer steps; and tests the check with none, some and all of the indexes.
