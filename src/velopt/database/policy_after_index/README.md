# Index first, policy second

`database.policy_after_index`

## Problem

Row-level security lets each tenant see only its rows. PostgreSQL then checks the policy before any
operator that might leak something about a hidden row, for example through an error message. Text
search and similarity operators are not marked as safe. So a search with `@@` no longer uses its
index: it reads the whole table, checks the policy for every row, and only then looks at the text.

## When to use it

- A table has row-level security and a search over a GIN or GiST index.
- `EXPLAIN` shows a sequential scan as the application's role, and an index scan as the owner.
- The policy depends on a setting such as `app.tenant` and not on the database user.

## Approach

Let a function with the rights of the table's owner do the search. For the owner the index works.
The function then applies the very same condition as the policy, so the caller sees what the policy
would have shown. Because such a function goes around the policy, make it as narrow as possible.

## Baseline implementation

[baseline.py](baseline.py) runs the search on the table and leaves the rest to the policy.

## Optimized implementation

[optimized.py](optimized.py), `create_policy_search`:

- It reads the condition from the policy in the catalog. Nobody has to write it a second time.
- The body is bound to its tables, functions and operators when the function is created, and
  `search_path` is fixed. A caller cannot replace anything with an object of the same name.
- Without a caller identity there are no rows, even if the policy is less strict.
- Only one role may call it. It returns only the columns you name, and that role must be allowed to
  read them.
- It refuses tables for which the result could differ from the policy: several policies, one that
  asks for the current user, or a policy that binds the owner too.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one. It makes the function
for `pg_monitor`, a role that exists on every server, and rolls everything back.

```python
import os

import psycopg

from velopt.database import create_policy_search

with psycopg.connect(os.environ["VELOPT_TEST_DSN"]) as connection:
    connection.execute("CREATE SCHEMA policy_demo")
    connection.execute("SET search_path = policy_demo")
    connection.execute("CREATE TABLE doc (id bigint, tenant text, words tsvector)")
    connection.execute("INSERT INTO doc VALUES (1, 'a', 'red'), (2, 'b', 'red')")
    connection.execute("GRANT SELECT ON doc TO pg_monitor")
    connection.execute("ALTER TABLE doc ENABLE ROW LEVEL SECURITY")
    connection.execute(
        "CREATE POLICY own ON doc FOR SELECT USING (tenant = current_setting('app.tenant', true))"
    )
    create_policy_search(
        connection,
        "doc_search",
        "doc",
        columns=["id"],
        match_column="words",
        identity="app.tenant",
        role="pg_monitor",
    )
    connection.execute("SET app.tenant = 'a'")
    print(connection.execute("SELECT * FROM doc_search('red')").fetchall())  # [(1,)]
    connection.rollback()
```

Run the example with `velopt demo database.policy_after_index`.

## Benchmark

```bash
velopt bench database.policy_after_index --quick
```

Three searches for rare words as one of seven tenants, through the policy alone and through the
function. The rows must be equal. It needs a server whose user may create roles, and is skipped
without one.

## Time complexity

The policy alone reads all n rows. The function reads the m rows the index finds, so the gain is
large when m is much smaller than n.

## Space complexity

O(1) on the server for the plan, O(result) for the rows.

## Trade-offs

- **It moves a security decision into a function.** Review it like the policy, and test it for every
  kind of caller. If the plain search is fast enough, keep the plain search.
- For words that occur in most rows, or for small tables, both ways read everything.
- If the policy's own condition has an index and leaves few rows for each tenant, the plain search
  is fast already.
- The caller's `ORDER BY` and `LIMIT` are applied after the function has returned all visible
  matches.
- No function is needed to narrow by a column compared with an operator that is marked leakproof,
  such as equality on integers, text or `uuid` (`pg_proc.proleakproof`; not on `numeric` or enums).
  Such a condition may use its index before the policy, and the other conditions are then checked on
  the rows it leaves.

## Limitations

- **When the policy changes, create the function again, in the same transaction.** It has a copy of
  the condition.
- The operator sees hidden rows. If it can raise an error that depends on a row, or if response
  times are watched closely, a caller can learn that such rows exist. That is what the policy's
  order protects against.
- A function used by the policy that asks for the current user *inside* is not recognised; it would
  see the owner.
- Supported is one permissive policy for `SELECT` or `ALL`, and a table without `FORCE ROW LEVEL
  SECURITY`. Everything else is a `ValueError`, and nothing is created.
- Creating it needs the rights of the table's owner. `operator` and `argument` are SQL text from the
  program.

## Tests

`tests/database/policy_after_index` compares the function with the policy for eight callers and five
searches, on rows with missing values, shared rows and a policy with a subquery. It counts full
scans and index scans, tries to call the function as another role and to slip in tables and
functions of the same name, and checks each refusal.
