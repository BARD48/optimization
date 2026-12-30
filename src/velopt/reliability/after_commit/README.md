# Effects after the commit

`reliability.after_commit`

## Problem

Inside a transaction, the code sends a mail, puts a message on a queue or clears a cache. Then a
later statement fails and the transaction is rolled back. The mail about an order that does not
exist is on its way. Even without an error, a worker that gets the message at once may look for a
row that is not committed yet.

## When to use it

- Work in a database has effects outside of it.
- An effect without the work is worse than work without the effect.

## Approach

Register the effect where it belongs in the code, and run it after the commit. Forget it when the
transaction, or the savepoint it was registered in, is rolled back.

## Baseline implementation

[baseline.py](baseline.py) lets effects happen at once, inside the transaction.

## Optimized implementation

[optimized.py](optimized.py), class `AfterCommit`, for one connection:

- `atomic()` begins a transaction, or sets a savepoint when one is open. An exception undoes it.
- `on_commit(hook)` puts the hook on the list of the innermost block. A block that ends well passes
  its list to the block around it; one that is undone drops it. The list of the outermost block runs
  after `COMMIT`.
- A hook that raises is reported through `on_error`, and the next one runs.

## Usage

```python
import sqlite3

from velopt.reliability import AfterCommit

db = sqlite3.connect(":memory:", isolation_level=None)
db.execute("CREATE TABLE orders (item TEXT)")
work = AfterCommit(db.execute)

for item, fails in (("tea", False), ("cup", True)):
    try:
        with work.atomic():
            db.execute("INSERT INTO orders VALUES (?)", (item,))
            work.on_commit(lambda item=item: print("mail about", item))
            if fails:
                raise RuntimeError("payment refused")
    except RuntimeError as error:
        print(item, "rolled back:", error)

print(db.execute("SELECT item FROM orders").fetchall())
db.close()
```

Run the example with `velopt demo reliability.after_commit`.

## Benchmark

```bash
velopt bench reliability.after_commit --quick
```

Orders are written and a mail is sent for each. Some orders fail in the end. The rows, and the mails
for these rows, must be the same. Reported are the mails without an order.

## Time complexity

O(1) for each hook, plus one statement at both ends of a block.

## Space complexity

One reference for each registered hook until the transaction ends.

## Trade-offs

- **At most once.** If the process ends between the commit and the hook, the effect never happens.
  When it must happen, write it into a table in the same transaction and let a worker send it from
  there (an outbox).
- The caller waits for the hooks. Let them start slow work, not do it.
- A hook reads committed data and cannot change the transaction any more.

## Limitations

- The connection must be in autocommit mode, so that `BEGIN` comes only from here: for `sqlite3`,
  `isolation_level=None`.
- Do not catch a database error inside a block and go on. With PostgreSQL, the transaction is then
  aborted and `COMMIT` rolls it back without an error, but hooks would run. Put the statement that
  may fail into its own `atomic()`.
- Hooks run in order, after the outermost block. A hook may open a new `atomic()`.
- An error raised by `on_error` itself reaches the caller. `KeyboardInterrupt` and the like in a hook
  end the remaining ones.
- One object for each connection, one thread at a time. Synchronous drivers only.
- A result that arrives late from another task may change a record only after the record is
  committed. Let that task wait for a signal which an `on_commit` hook sets, with a time limit,
  because a rolled-back transaction never sends it.

## Tests

`tests/reliability/after_commit` compares random nested blocks with the rows that SQLite really
kept, and covers failing hooks, a failing commit, hooks that open transactions, interrupts, and use
outside of a block.
