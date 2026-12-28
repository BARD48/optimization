# One count per question

`database.split_counts`

## Problem

An overview needs several numbers from one table: open, late, unassigned. The well-known single
query with `SUM(CASE WHEN ...)` per number reads the table only once, but it reads all of it. When
the rows hold long texts, that one pass is expensive, and no index can help.

## When to use it

- Several counts over one table whose rows are wide.
- Each condition is answered by an index that already exists or is worth having.
- The numbers are shown together and must agree with each other.

## Approach

Write each count as a question of its own, so that each is answered from its index without opening a
row, and put all of them in one statement, so that they see the same state.

## Baseline implementation

[baseline.py](baseline.py) builds one `SELECT` with a conditional count for each condition.

## Optimized implementation

[optimized.py](optimized.py) builds `SELECT (SELECT count(*) ... WHERE a), (SELECT count(*) ...
WHERE b)`. The input is a mapping from label to condition and the output a mapping from label to
count.

## Usage

```python
import sqlite3

from velopt.database import count_each

connection = sqlite3.connect(":memory:")
connection.execute(
    "CREATE TABLE cases (id INTEGER PRIMARY KEY, state TEXT, due INTEGER, body TEXT)"
)
connection.execute("CREATE INDEX cases_state ON cases (state, due)")
connection.executemany(
    "INSERT INTO cases (state, due, body) VALUES (?, ?, ?)",
    [("open" if n % 3 else "closed", n, "long text") for n in range(30)],
)
questions = {"open": "state = 'open'", "late": "state = 'open' AND due < :today"}
print(count_each(connection, "cases", questions, {"today": 10}))
connection.close()
```

## Benchmark

```bash
velopt bench database.split_counts --quick
```

Four counts over wide rows. Both variants run on the same database with the same indexes.
`vm_steps` counts the instructions the database executed.

## Time complexity

O(index entries that match) for each count, against O(rows × conditions) with every row opened.
Without a fitting index a count reads the table: then it is O(rows) for each condition.

## Space complexity

O(1), besides the indexes.

## Trade-offs

- **Without the indexes this is slower**: one full pass per condition instead of one in total. The
  experiment `database.rewrite_without_index` shows it. Judge the statement and its indexes together.
- Many conditions of which only one or two have an index are better served by one pass.
- A condition that most rows meet still walks most of its index. That is cheaper than opening the
  rows, but not free.
- An index costs space and time on each write. Do not add one for a number shown once a day.

## Limitations

- Conditions become part of the SQL. Write them in the program and pass values as parameters.
- An index answers a count alone only if it holds every column of the condition.
- SQLite allows 2,000 result columns, so at most as many conditions.
- A bad table name raises `ValueError`, everything else `sqlite3.Error`.
- Other databases: the statement is standard SQL. PostgreSQL answers from an index alone only for
  pages that vacuum has marked as visible to all.

## Tests

`tests/database/split_counts` compares both ways on random rows with NULLs, on an empty table, and
with parameters, reads the plan to see that no count opens the table, and checks that the numbers
agree while another connection writes.
