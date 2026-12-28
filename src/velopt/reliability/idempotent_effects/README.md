# Idempotent effects

`reliability.idempotent_effects`

## Problem

A queue, a webhook or an impatient client delivers the same request twice, and the money is booked
twice. Storing "done" after the effect is not enough: a crash between the two brings the effect
back.

## When to use it

- Deliveries can repeat, and the sender gives each one a stable key.
- The effect is a change in a database, or a call to an outside system that cannot recognise
  repetitions itself.

## Approach

Store the key in the same transaction as the effect. Then either both exist or neither does. For an
effect outside the database this is impossible, so record its start before and its result after, and
answer "unknown" if only the start is there.

## Baseline implementation

[baseline.py](baseline.py) runs the effect in a transaction for every delivery.

## Optimized implementation

[optimized.py](optimized.py) keeps one table beside the data it protects:

1. `once` opens a transaction that takes the write lock, so that a second delivery of the same key
   waits for the first.
2. If the key is known, the stored result is returned. A hash of the content is compared first; the
   same key with other content raises `KeyReused`.
3. Otherwise the key is inserted, the effect runs through the same connection, its result is stored,
   and all of it is committed together. An error undoes all of it.
4. `once_outside` commits the start, runs the effect, and then commits the result. If a later
   delivery finds a start without a result, it raises `EffectUnknown` instead of guessing. After
   a look at the other side, `settle` or `forget` ends that state.
5. `purge` removes old results and keeps everything unknown.

## Usage

```python
import sqlite3
from velopt.reliability import EffectLog

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE stock (item TEXT, amount INTEGER)")
db.commit()
log = EffectLog(db)


def add_stock(connection):
    connection.execute("INSERT INTO stock VALUES ('bolt', 10)")
    return "added"


order = {"item": "bolt", "amount": 10}
print(log.once("order-17", order, add_stock), log.once("order-17", order, add_stock))
print(db.execute("SELECT count(*) FROM stock").fetchone())
db.close()
```

Run the example with `velopt demo reliability.idempotent_effects`.

## Benchmark

```bash
velopt bench reliability.idempotent_effects --quick
```

Every fifth payment is delivered twice. The answers of both variants must be equal. The figure to
look at is `booked`, which should equal `payments`. The database is in memory, so the time shows
the cost of the log itself.

## Time complexity

O(log n) per delivery for n stored keys.

## Space complexity

O(n) rows with a key, a hash and the result, until `purge`.

## Trade-offs

- It adds a lookup and two small writes to each new effect. They share the commit of the effect, so
  on a disk they weigh little.
- If the effect is naturally repeatable (setting a value, inserting with a unique key), no log is
  needed.
- If the outside system accepts an idempotency key of its own, send it the key. That is better than
  `EffectUnknown`, because it really knows.

## Limitations

- The effect must not commit or roll back. If it does, `RuntimeError` is raised. After an early
  commit the key stays "unknown" until somebody settles it.
- After `purge` a repetition counts as new. Keep results longer than the longest possible delay of a
  repetition.
- Content and results are JSON; `TypeError` otherwise. The result comes back as JSON reads it, so a
  tuple becomes a list, already in the first answer.
- `EffectUnknown` is also raised while another process is still working on the same outside effect.
- One connection and one log per thread. The calls block; use `asyncio.to_thread` with a connection
  made in that thread. The write lock is held for the length of the effect, so keep it short.

## Tests

`tests/reliability/idempotent_effects` kills a real process in the middle of both kinds of effect and
checks what is left, lets several threads deliver the same key at once, and covers reused keys,
failing effects, effects that commit, results that are `None`, settling, forgetting and purging.
