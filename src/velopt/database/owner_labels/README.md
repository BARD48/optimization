# Label connections with their owner

`database.owner_labels`

## Problem

"Too many connections." The server has one limit for all programs, and the list of its sessions
shows ninety equal lines: the same user, the same database, `idle`. Which program holds them, and
for what, can only be guessed, so somebody restarts one after the other.

## When to use it

- More than one program, or more than one pool of a program, connects to a server.
- You want to know in an incident who holds the connections, and before one who is growing.

## Approach

Every connection can carry a name that the server shows. Use it in one form everywhere,
`service/purpose`, send it with the login, and group the list of sessions by it.

## Baseline implementation

[baseline.py](baseline.py) connects without a name and counts sessions by state.

## Optimized implementation

[optimized.py](optimized.py):

1. `owner_label` builds the name. The server cuts names after 63 bytes and garbles what is not plain
   ASCII, so both are dealt with here, and the purpose always keeps some room.
2. `labelled_connect` puts it into the login. No statement is added.
3. `relabel` is for a connection from a pool. The server reports the present name to the client, so
   nothing is sent if it is right. Otherwise it is one short statement, which a pipeline can carry
   along with the next query.
4. `connections_by_owner` groups all sessions of the server by label, user and state, and compares
   them with the limit. Sessions without a label are a group of their own and not hidden.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os

from velopt.database import connections_by_owner, labelled_connect, relabel

DSN = os.environ["VELOPT_TEST_DSN"]

with labelled_connect(DSN, "shop", "checkout", autocommit=True) as connection:
    # later, for another task: the label and the first query share one round trip
    with connection.pipeline():
        relabel(connection, "shop", "search")
        found = connection.execute("SELECT 42")
    print(found.fetchone())

    report = connections_by_owner(connection)
    print(f"{report.used} of {report.limit}")
    for group in report.groups:
        print(group.count, group.service or "(no label)", group.purpose, group.state)
```

With a pool, give the label in its connection arguments, and call `relabel` after taking a
connection if the purposes share the pool.

## Benchmark

```bash
velopt bench database.owner_labels --quick
```

Opens connections for several purposes and asks who they are. `owners_told_apart` is the answer.
The time is that of opening connections. It needs a server and is skipped without one.

## Time complexity

Nothing at login. `relabel` costs O(1) and no message if the label is right. The report is one
query, O(sessions).

## Space complexity

63 bytes for each session, which the server has reserved anyway.

## Trade-offs

- A database user for each service tells the services apart as well, enforces rights, and can have a
  limit of its own (`ALTER ROLE ... CONNECTION LIMIT`). The purpose within a service still needs a
  label.
- The more often a pooled connection changes its purpose, the more statements. Label pools rather
  than single uses if that is precise enough.
- A comment in the SQL text (`/* checkout */`) reaches the log and the statistics of statements, but
  not idle connections.

## Limitations

- **Labels are readable by every user of the server.** No personal data, and nothing with endless
  values such as request numbers.
- Behind a pooler such as PgBouncer, the server sees the pooler's connections. It passes the name on
  for the session or transaction that uses one.
- The label is a courtesy and not a proof: a program can call itself anything.
- Two names that differ only in accents or other special letters become one.
- Without the role `pg_read_all_stats`, the states of other users' sessions are `hidden`. Labels and
  counts are complete.
- `relabel` in a transaction is undone by its rollback. One thread at a time per connection.

## Tests

`tests/database/owner_labels` checks labels of difficult texts against what the server really keeps,
counts of known connections in several states, unlabelled ones, the view of an ordinary user, and
for `relabel` that a right label sends nothing, in every transaction state and in a pipeline.
