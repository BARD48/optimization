# Writing counters behind

`reliability.write_behind`

## Problem

Each view, click or used token adds one to a row. Every one of these additions is a transaction of
its own, the busiest rows are locked most of the time, and a request waits for a write that it does
not care about.

## When to use it

- Many small additions to a limited number of keys: views, usage, quotas, statistics.
- Losing the last second in a crash is acceptable.

## Approach

Add up in memory, and let one thread write the sums from time to time. If a write fails, put its
sums back. At the end, write the rest.

## Baseline implementation

[baseline.py](baseline.py) writes each event when it happens.

## Optimized implementation

[optimized.py](optimized.py), class `WriteBehind`:

- `add(key, amount)` changes a dictionary under a short lock. It never waits for the store.
- A thread takes the whole dictionary and calls `write` with it, after `interval` seconds or
  `max_events` additions. Meanwhile, a new dictionary takes further additions.
- If `write` raises, both dictionaries are added together and the next interval tries again.
- `close()` ends the thread and writes the rest in the caller's thread, so that an error is seen.

## Usage

```python
from velopt.reliability import WriteBehind

table = {}


def write(sums):  # one transaction in real life
    for page, count in sums.items():
        table[page] = table.get(page, 0) + count


with WriteBehind(write, interval=1.0, max_events=1000) as views:
    for page in ["home", "prices", "home", "home"]:
        views.add(page)
print(table)
```

In SQL: `INSERT ... ON CONFLICT (page) DO UPDATE SET count = count + excluded.count`. Run the
example with `velopt demo reliability.write_behind`.

## Benchmark

```bash
velopt bench reliability.write_behind --quick
```

The same events are counted in an SQLite table both ways. All counts must be equal at the end.
Time and the number of transactions are reported.

## Time complexity

O(1) for `add`. A write is O(number of different keys since the last one).

## Space complexity

O(number of different keys that wait), at most `max_keys`.

## Trade-offs

- **A crash loses what was not written yet**: normally at most one `interval` or `max_events`
  additions, and those that came during a write. While the store is down, everything since then is
  at risk. Do not count money this way.
- The store is behind by the same time. A limit that is checked there reacts late.
- With one thread and rare events there is nothing to add up, and a direct write is simpler.

## Limitations

- `write` must be all or nothing. If it stores a part and then raises, that part is counted twice.
  The same happens if a commit succeeded but its answer was lost.
- Sums of floats may differ in the last digit from adding them in the table one by one. Integers and
  `Decimal` are exact.
- `WriteBehindFull` for a new key when `max_keys` wait, which happens only while writing fails.
- Without `close`, the last sums are never written: the thread is a daemon.
- Each process has its own memory. Start it after a fork, not before.
- Thread-safe. `add` may be used in async code; `flush` and `close` block.

## Tests

`tests/reliability/write_behind` checks exact totals with many threads and random failures, each
trigger, sums that come back after an error, the bound on keys, closing during a failure, and that
no thread is left.
