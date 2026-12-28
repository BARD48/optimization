# A shared limit that survives its store

`reliability.local_share`

## Problem

Several instances share a limit: ten calls at once to a partner, for all of them together. A shared
store counts. When the store is down, either every instance stops, although the partner is fine, or
the limit is dropped, and all of them fall on the partner together.

## When to use it

- A limit of simultaneous work holds for all instances of a service.
- The number of instances is known, at least roughly.
- Working with less than the full limit for a while is better than not working.

## Approach

Count with leases in a shared store while it can be reached. Give each instance a fixed part of the
limit for the time when it cannot. When the store is back, tell it first what is still in use.

## Baseline implementation

[baseline.py](baseline.py) knows only the store. Without it, all wait or, with `open_when_down`,
nobody does.

## Optimized implementation

[optimized.py](optimized.py):

- `SqliteLeases` keeps leases in a table. `take` removes expired ones, counts, and adds one, in a
  single transaction. All times are computed by the store, so clocks of the instances do not matter.
- `SharedLimiter.acquire` asks the store. If that fails, it compares what this instance holds with
  its own part, and leaves the store alone for `retry_after` seconds.
- After an outage, every lease that is in use here is entered again before the next question, also
  above the limit. New leases are then given only when the total has fallen below the limit.
- `renew` returns `False` when a lease has expired. Holders that die are forgotten in the same way.

Any object with the four methods of `LeaseStore` can take the place of `SqliteLeases`.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.reliability import SharedLimiter, SqliteLeases

with tempfile.TemporaryDirectory() as folder:
    store = SqliteLeases(Path(folder) / "leases.db")
    limiter = SharedLimiter(store, "partner", limit=2, instance=0, instances=2)
    leases = [limiter.acquire() for _ in range(3)]
    print("got", sum(lease is not None for lease in leases), "of 3")
    for lease in leases:
        if lease is not None:
            limiter.renew(lease)  # now and then during long work; stop if it returns False
            limiter.release(lease)
    store.close()
```

Run the example with `velopt demo reliability.local_share`.

## Benchmark

```bash
velopt bench reliability.local_share --quick
```

Four instances want more than the limit in every step; in the middle third the store is switched
off. While it is there, all variants must grant the same number. Reported is the largest number at
once, with the store and without it.

## Time complexity

O(number of leases) in the store for each `acquire`, one transaction.

## Space complexity

One row for each lease, and one entry in the instance that holds it.

## Trade-offs

- A fixed part is fair, not clever: during an outage a busy instance cannot use what an idle one
  leaves.
- With a limit smaller than the number of instances, some of them have a part of zero and wait.
- Each permit costs a round trip to the store. For very short work, count per instance only.

## Limitations

- **The limit holds exactly while the store is reachable for all.** If only some instances lose it,
  the others may use the whole limit while these use their part. The same is true for a moment when
  an outage begins with leases unevenly spread. The total is then at most the limit plus the parts of
  the instances that are cut off.
- The parts add up only if every instance has its own number and all agree on `instances`.
- A lease that is not renewed in time ends, even if its holder is still working. Choose
  `lease_seconds` well above the longest pause between two calls of `renew`.
- `SqliteLeases` serves one machine. For several, write the same statements for a database server
  and use its clock.
- `acquire` never waits for a permit, but for the store it may, up to its `timeout`, while other
  threads of this instance wait behind it. From async code, use a thread.

## Tests

`tests/reliability/local_share` checks the limit with many threads and instances, expiry by the
store's clock with instances whose clocks are wrong, outages at every kind of call, the return of the
store with leases above the limit, and a store that is locked for real.
