# Sample what the server is waiting for

`database.session_samples`

## Problem

Statement statistics say how long statements took in total. They do not say whether that time was
spent computing, reading, waiting for a lock or waiting for the client. And a transaction that
stays open while its program does something else, holding locks and keeping old row versions alive,
is in no statement's time at all.

## When to use it

- Statements are slow at times and fast when run alone.
- Connections or locks run out, and nobody knows who holds them.
- The server cannot be changed: this needs no extension and no restart.

## Approach

`pg_stat_activity` shows for each session what it runs, what it waits for and since when. Read it
at a fixed interval from a separate, named connection and count what is seen. A state found in `n`
samples took about `n` times the interval, summed over sessions. Active and waiting for nothing
counts as `running`. For a session idle in a transaction, keep its last statement and the ages of
the transaction and of the state.

No parameter or literal may end up in the report. Statement texts are normalised first; grouping
uses the query identifier where the server computes one.

`measurement.stack_sampler` samples the program, `measurement.wait_histogram` measures a wait that
the program knows about. `database.owner_labels` gives sessions the names this report groups by,
and `database.relation_reads` tells which table the reads went to.

## Baseline implementation

[baseline.py](baseline.py), `Totals`, adds up calls and seconds for each statement text.

## Optimized implementation

[optimized.py](optimized.py), `SessionSampler`, takes a function that connects. The connection is
autocommit, so that each sample sees the present, and read only; it leaves itself out. `run(stop)`
or `with sampler.running():` sample, `report()` gives the groups with the real mean interval, the
longest gap, the failed samples and the time the samples took. `with_statement_totals` adds calls
and total time from `pg_stat_statements` if it can be read, and gives `None` otherwise.

## Usage

This snippet needs a server; `scripts/postgres.py` starts a disposable one.

```python
import os
import threading

import psycopg

from velopt.database import SessionSampler

sampler = SessionSampler(lambda: psycopg.connect(os.environ["VELOPT_TEST_DSN"]), interval=0.05)
sampler.run(threading.Event(), samples=10)
report = sampler.report()
for group in report.groups[:10]:
    print(group.activity, group.wait_event, round(group.seconds, 2), group.statement)
sampler.close()
```

## Benchmark

```bash
velopt bench database.session_samples --quick
```

A transaction stays open, a second waits for its row and a third sleeps. Both variants make the
same changes. `lock_waits_named` and `open_transactions_named` count the groups that say so;
statement totals have none. The data set `brief` is shorter than the interval, and the samples may
miss everything. It needs a server and is skipped without one.

## Time complexity

One query per interval, O(sessions), and O(length of the statement texts) to normalise them.

## Space complexity

O(`max_groups`), however long it runs.

## Trade-offs

- A sample is an estimate. What is shorter than the interval is seen by chance; in sum over many
  such events the estimate is right on average, for a single one it says nothing.
- A shorter interval costs more: one more session and one more query each time.
- Statement totals count every call exactly. Use both.

## Limitations

- PostgreSQL 14 or newer. Query identifiers need `compute_query_id` or a loaded
  `pg_stat_statements`; without them groups are formed from the normalised text.
- Only the current database. A role without `pg_read_all_stats` sees other roles' sessions without
  state; they are counted as `hidden`.
- Parallel workers are sessions of their own here, so seconds can add up to more than elapsed time.
- The longest ages are those that were seen, not the final ones.
- `normalise` errs towards removing: `SET`, `CREATE` and other such statements keep two words, a
  string with a backslash leaves the first word only. Names stay, so a value written by mistake
  where a name belongs stays too. Application names are kept as they are.
- `with_statement_totals` totals are since the last reset of the extension, not of this sampling.
- A lost connection is counted in `failed` with the name of the error; the time around it is
  missing. Set `connect_timeout`, or a sample can hang as long as a connect can.

## Tests

`tests/database/session_samples` checks the normalising on texts with secrets in every kind of
literal, the arithmetic, bounds and lost connections with a fake connection and clock, and on a
server a lock wait, a sleeping statement, open and failed transactions, a role that sees little,
and a sampler whose connection is cut.
