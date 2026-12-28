# Converting text without an exception block

`database.convert_without_exceptions`

**An experiment.** It is safe, and the conversion itself becomes clearly cheaper. It is kept here
because it needs PostgreSQL 16 and because the better answer is usually to convert each value once,
when it comes in.

## Problem

A text column must become numbers or dates, and some values are none. The usual helper is a PL/pgSQL
function that converts and catches the error. Its `EXCEPTION` block is a subtransaction for every
row, also for good values, and every bad value builds a complete error only to throw it away.

## When to use it

- PostgreSQL 16 or newer.
- Such a function is called for very many rows, again and again, and `EXPLAIN ANALYZE` shows that
  the time is spent there.

## Approach

`pg_input_is_valid(text, type)` uses the same parser as the conversion and says yes or no without an
error. Ask it first and convert only what is valid.

## Baseline implementation

[baseline.py](baseline.py) creates a function that converts inside a block with `EXCEPTION WHEN
data_exception`.

## Optimized implementation

[optimized.py](optimized.py), `create_converter(connection, name, type_name)`, creates the function
`name(text)` that asks first. It is deliberately not a function in SQL: the planner could inline
that one and convert a constant argument before the condition is tested.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

import psycopg

from experiments.database.convert_without_exceptions import create_converter

with psycopg.connect(os.environ["VELOPT_TEST_DSN"], autocommit=True) as connection:
    create_converter(connection, "pg_temp.to_date_or_null", "date")
    query = "SELECT pg_temp.to_date_or_null(%s)"
    for text in ("2024-02-29", "2024-02-30", "soon"):
        print(text, connection.execute(query, (text,)).fetchone()[0])
```

## Benchmark

```bash
velopt bench database.convert_without_exceptions --quick
```

One query converts a column in which one value in ten is no number. Number of rows, number of valid
ones and sum must be equal. It needs a server and is skipped without one.

## Time complexity

O(length) for each value in both versions. Good values are parsed twice here; what is saved is the
subtransaction, and for bad ones the error.

## Space complexity

O(1).

## Trade-offs

**Why it is not recommended in general:** it makes a detour cheaper that is best not taken. Both
functions run PL/pgSQL for every row, and good values are parsed twice here. The code is tied to
PostgreSQL 16. If your profile shows that such a function is what a query spends its time on, and
the texts cannot be converted once and stored, use it.

What helps instead:

- Check and convert the values once, when they come in, and store them with their real type.
- When an import is the place, `COPY ... (ON_ERROR ignore)` (PostgreSQL 17) skips bad rows by
  itself.
- For one simple format, a regular expression in a `CASE` needs no function at all.

The exception block is still the right tool when the conversion is more than one cast.

## Limitations

- Only for conversions by the input function of a type, which is what `'text'::type` does. `to_date`
  and `to_number` with a format have no such question.
- For built-in types without length or precision. An extension's type whose parser still raises
  errors raises them here too. A domain's `CHECK` was not looked at.
- `ValueError` for a type the server does not know.
- What is valid can depend on the session, for example on `DateStyle`, so the function is `STABLE`
  and cannot be used in an index.
- The function belongs to the one who creates it, and everybody may call it, as usual in PostgreSQL.

## Tests

`tests/experiments/database/convert_without_exceptions` compares both functions for hard texts of
ten types (limits, overflow, blanks, special words, broken arrays and documents), for constants,
NULL and parallel queries, and checks that other errors are not hidden.
