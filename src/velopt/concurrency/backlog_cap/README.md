# Backlog cap

`concurrency.backlog_cap`

## Problem

Only the running work is limited. A class that sends more than it is served queues without bound,
its items wait longer than anybody waits for them and expire, and whatever stands behind them
waits too.

## When to use it

- Producers can be faster than workers, and waiting items have a time limit.
- A refusal at the door with a number is useful to the producer.
- Several processes share one queue on one machine.

`claim_gate` stops workers from claiming while the next stage is full, `two_lanes` separates heavy
work, and `waiting_room` is the same idea inside one process with a place in line; this limits what
waits, per class, across processes.

## Approach

Count the waiting items and insert in one transaction. Items that leave, by being taken,
cancelled or expired, free their place.

## Baseline implementation

[baseline.py](baseline.py) accepts every item into an unbounded queue.

## Optimized implementation

[optimized.py](optimized.py): `BacklogCap.offer` returns whether the item was accepted, how many
wait before it and which limit refused it; `take`, `cancel` and `waiting` do the rest. Expired
rows are removed at the start of every call.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.concurrency import BacklogCap

with tempfile.TemporaryDirectory() as folder:
    queue = BacklogCap(Path(folder) / "q.db", per_class={"mail": 1}, total=10)
    assert queue.offer("mail", "first").accepted
    refused = queue.offer("mail", "second")
    assert (refused.accepted, refused.ahead, refused.refused_by) == (False, 1, "class")
    queue.close()
```

## Benchmark

```bash
velopt bench concurrency.backlog_cap --quick
```

A simulated worker under a flood of bulk items next to a little urgent work. The share of accepted
items that expired, the urgent items served and the longest line are reported.

## Time complexity

One transaction per call; counting reads the waiting rows of a class, at most its limit.

## Space complexity

At most `total` rows.

## Trade-offs

- A refused producer must cope with it: retry later or tell its caller.
- A transaction on disk per call is far slower than a list in memory.
- With a total limit, one class can still fill what the others have not used.

## Limitations

- Raises `ValueError` for an unknown class or wrong limits.
- `take` removes the item; to survive a dying worker use `leased_jobs`.
- Order is first in, first out, without priorities.
- One machine; SQLite on a network file system does not lock reliably.

## Tests

`tests/concurrency/backlog_cap` covers both limits, taken, cancelled and expired items, concurrent
producers in threads and in two connections, and a failed transaction.
