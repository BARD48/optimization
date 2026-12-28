# Newest N

`memory.newest_n`

## Problem

A program shows the last twenty events of each device, but stores every event it has ever received
and cuts the last twenty out of the list. The list grows for as long as the process runs.

## When to use it

- Only the newest few items are ever read: activity lists, last errors, recent values.
- The stream does not end, or its length is unknown.

## Approach

Apply the limit when an item comes in. Keep the N newest of each key and forget the rest at once.
Limit the number of keys too, or the keys become the leak.

## Baseline implementation

[baseline.py](baseline.py) appends every item, and sorts and cuts when asked.

## Optimized implementation

[optimized.py](optimized.py), `NewestN`:

1. For each key a heap holds the N newest items with the oldest on top. A new item replaces the top
   if it is newer, and is forgotten if it is not.
2. Newer means a later `at`. With equal times the later arrival is newer, which is also the rule when
   no time is given at all.
3. With `max_keys`, the key that has not received anything for the longest time is dropped.

## Usage

```python
from velopt.memory import NewestN

recent = NewestN(limit=2, max_keys=1000)
recent.add("pump", "started", at=10)
recent.add("pump", "stopped", at=30)
recent.add("pump", "warm", at=20)  # arrives late

print(recent.newest("pump"))  # ['stopped', 'warm']
print(recent.newest("valve"))  # []
```

Run the example with `velopt demo memory.newest_n`.

## Benchmark

```bash
velopt bench memory.newest_n --quick
```

A stream of events with slightly mixed times is fed in, and the newest of a key are read now and then.
All answers are compared; `items_held` is what is stored at the end.

## Time complexity

Adding is O(log N). Reading is O(N log N) for the N items of one key; the baseline sorts the key's
whole history.

## Space complexity

At most `limit` × `max_keys` items. The baseline grows with the stream.

## Trade-offs

- If items always arrive in order and you need no times, `collections.deque(maxlen=N)` for each key
  is simpler and quicker.
- What is forgotten is gone. If somebody may ask for more later, store the history in a database and
  keep only the newest in memory.
- Adding costs more than an append.

## Limitations

- All times of one key must be comparable with each other; a mixture raises `TypeError`, and the
  item is not added. Leaving `at` out means time 0, so do not mix items with and without a time.
- Dropping a key forgets its items without a message.
- `limit` and `max_keys` below 1 raise `ValueError`.
- Safe between threads. "Arrived last" then means the order in which the threads got the lock.

## Tests

`tests/memory/newest_n` compares random streams with the complete history, and covers ties, late
items, items that cannot be compared, both bounds, mixed times and threads.
