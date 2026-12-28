# A connection budget that can be checked

`database.connection_budget`

## Problem

A pool of ten connections sounds small. Four worker processes on two machines make eighty of it, and
the background jobs, the reports and a migration come on top. The server allows a hundred. Nobody
adds this up, because every pool is set in another file, and nothing goes wrong until the database
is slow one day, every pool fills up, and logins are refused.

## When to use it

- Several programs, processes or replicas use one server.
- Pool sizes are set in different places, or replicas are added automatically.
- Roles have connection limits of their own.

## Approach

Write the deployment down as data: who opens how many connections, in how many copies. Compute the
sum for the server and for each role, compare it with what is allowed, and name those who contribute
most. Run the check in a test or in the release pipeline.

## Baseline implementation

[baseline.py](baseline.py) compares each pool's own maximum with the limits, as people do when they
review one file.

## Optimized implementation

[optimized.py](optimized.py):

- `Use` is one kind of process: `(ceiling + single) * processes * replicas` connections at most.
  `single` stands for the ones outside the pool, which are easily forgotten.
- `Budget` is what the server allows, minus the places that must stay free for an operator and for
  monitoring.
- `check_budget` returns a `Finding` for every limit that can be exceeded, with the largest
  contributors first. As text it is one line for a log.

## Usage

```python
from velopt.database import Budget, Use, check_budget

uses = [
    Use("web", ceiling=10, processes=4, replicas=2, single=1, role="app"),
    Use("jobs", ceiling=5, replicas=3, role="app"),
]
for finding in check_budget(uses, Budget(server=100, reserved=5, roles={"app": 90})):
    print(finding)
```

In a test: `assert check_budget(uses, budget) == []`. Run the example with `velopt demo
database.connection_budget`.

## Benchmark

```bash
velopt bench database.connection_budget --quick
```

Made-up deployments are checked in both ways. Every limit the baseline finds must be found, and each
sum must equal counting the connections one by one. `found_too_large` is the number of deployments
with a finding. The time does not matter here.

## Time complexity

O(u × r + u log u) for `u` uses and `r` roles with a limit.

## Space complexity

O(u).

## Trade-offs

- It counts the worst case, all pools full at once. That is rare, and it is what happens when the
  database gets slow. If the sum is too large, make pools smaller before you raise the server's
  limit: more connections do not make a busy server faster.
- With one program and one pool, comparing two numbers by eye is enough.

## Limitations

- It knows what you write down. Read the numbers from the real configuration where you can, or the
  model will age.
- While a release replaces processes, old and new ones run side by side. Count the replicas at that
  moment, not the usual number.
- Behind a pooler, check twice: the programs against the pooler's client limit, and the pooler's own
  pools against the server.
- `ValueError` for negative numbers, for two uses of the same name and for a server that has nothing
  left after the reserve. Plain data and pure functions: safe in any thread.

## Tests

`tests/database/connection_budget` covers the exact limit and one above, limits of roles, the order
of the contributors, empty input and wrong values, and compares sums with opening each connection on
seeded random deployments.
