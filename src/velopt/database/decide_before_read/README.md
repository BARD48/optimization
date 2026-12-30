# Decide before you read

`database.decide_before_read`

## Problem

A function reads rows and, some lines later, returns nothing because the caller has no right to them
or did not ask for them. The query ran for nothing. It happens when conditions are added over time
at the place where the data is used, not where it is read.

## When to use it

- The condition that drops the rows depends only on things known before the query: options, roles,
  settings, the kind of request.
- A good share of the requests drops the rows.

## Approach

Move the test in front of the query. Then prove that nothing changed: the early test must give the
same answer as the late one for every combination of its inputs.

## Baseline implementation

[baseline.py](baseline.py) reads first and applies the decision to the result.

## Optimized implementation

[optimized.py](optimized.py) has two functions:

- `load_if_needed` takes the decision as a required argument and runs no query if it is false.
- `first_disagreement` calls two tests with the full product of their possible inputs and returns
  the first combination on which they differ. Use it in a unit test of your project.

## Usage

```python
import sqlite3

from velopt.database import first_disagreement, load_if_needed


def late(role, detail):  # what the old code did after the query
    if role == "guest":
        return False
    return detail


def early(role, detail):  # the same, in front of it
    return detail and role != "guest"


assert first_disagreement(early, late, role=("owner", "guest"), detail=(True, False)) is None

connection = sqlite3.connect(":memory:")
connection.execute("CREATE TABLE history (id INTEGER PRIMARY KEY, event TEXT)")
connection.execute("INSERT INTO history (event) VALUES ('created')")
for role in ("owner", "guest"):
    print(
        role,
        load_if_needed(
            connection, "history", ["event"], needed=early(role, detail=True), order_by="id"
        ),
    )
connection.close()
```

## Benchmark

```bash
velopt bench database.decide_before_read --quick
```

Requests of which one in four needs its rows. `queries` counts the statements that ran.

## Time complexity

O(needed rows) instead of O(all rows asked for). The proof costs one call for each combination, in a
test, not at run time.

## Space complexity

Rows that are not needed are never in memory.

## Trade-offs

- If nearly every request needs the rows, nothing is gained.
- The rule now stands in front of the query. Remove the late test, or keep it on purpose as a second
  guard for permissions, but do not let two versions of one rule drift apart. The helper in a test
  prevents that.

## Limitations

- It does not work for conditions that depend on the rows themselves. Put those into `where`.
- If reading had an effect besides the rows, such as an error for a missing record, that effect is
  gone when nothing is read.
- `first_disagreement` proves equality only if `choices` has every possible value. The number of
  combinations is the product of all lists.
- `where` becomes part of the SQL; pass values in `parameters`. Bad names raise `ValueError`.
- Other databases: nothing here depends on the database.

## Tests

`tests/database/decide_before_read` compares both ways for every combination of flags, checks that
no statement runs when nothing is needed, that a wrong early test is found, and the errors.
