# Cached answers checked against their sources

`caching.dependency_validation`

## Problem

How long is a cached answer good? An expiry time is a guess. If it is long, callers see totals
without the order that was just placed. If it is short, answers that are still right are computed
again and again. Throwing all answers away at each change is right but wasteful: one edit ends the
answers about everything else.

## When to use it

- Answers are expensive and must not be out of date.
- All changes go through code, or a table, that can note them.
- An answer depends on a limited, known part of the data.

## Approach

Let each answer remember what it has read. Keep a log with a number for each change. An answer is
served if nothing it has read got a higher number since the reading began.

## Baseline implementation

[baseline.py](baseline.py) has two: `ExpiringAnswers` serves an answer until its time is over, and
`ClearedAnswers` drops all answers of a scope at any change in it.

## Optimized implementation

[optimized.py](optimized.py):

1. `ChangeLog` counts the changes of a scope and keeps, per item, the number of its last change.
2. Answers over a set ("all orders of ada") depend on a **topic**. A new item touches its topics,
   and an item that moves touches the old and the new ones, so such answers notice items they have
   never seen.
3. The number of the latest change is taken **before** the computation starts. A change during the
   computation gets a higher number, so the stored answer is found to be out of date at the next
   call.
4. A deleted item leaves a tombstone. When it is removed after `retention`, the log remembers up
   to which number it has forgotten changes. Answers older than that cannot be verified, so they
   count as changed. Deleting and creating the same item again is a change like any other.
5. After a successful check the entry moves up to the present number, so in quiet times a check is
   a comparison of two numbers.

## Usage

```python
from velopt.caching import ChangeLog, DependencyCache

orders = {1: ("ada", 10), 2: ("ada", 5), 3: ("bob", 7)}
log = ChangeLog(retention=3600)
cache = DependencyCache(log, max_entries=1000)


def total(customer):
    def compute(reads):
        reads.topic(customer)  # reads.item(7) for a single item
        return sum(amount for owner, amount in orders.values() if owner == customer)

    return cache.get("shop", ("total", customer), compute)


assert (total("ada"), total("bob")) == (15, 7)
orders[4] = ("ada", 100)
log.record("shop", 4, topics=("ada",))  # after the change is visible to readers
assert (total("ada"), total("bob")) == (115, 7)  # only ada's total was computed again
assert cache.stats()["changed"] == 1
```

If several processes write, implement `sequence` and `unchanged_since` over a table with a number
per change, and pass that object as the log.

## Benchmark

```bash
velopt bench caching.dependency_validation --quick
```

Totals per customer are asked for while orders change. The reference clears all answers at each
change, which is always right; all answers must be equal. Time and the number of computations
(`computed`) are compared.

## Time complexity

A check is O(1) if nothing changed in the scope, otherwise O(items and topics the answer has
read). `record` is O(topics of the item).

## Space complexity

The log holds one small entry per live item that was ever recorded, per topic, and per tombstone.
The cache holds at most `max_entries` answers with the names of what they have read.

## Trade-offs

- Every writer must call `record`. One that forgets it makes answers wrong without any sign, where
  an expiry would heal itself. If you cannot be sure, combine both: put the hour into the key.
- An answer that has read thousands of items is expensive to check. Use topics instead of single
  items.
- Topics that are too broad bring back the waste of clearing everything.
- If almost every change touches almost every answer, compute without a cache.

## Limitations

- The answer is only as right as the reads it reports. An item that was looked for and **not**
  found is a dependency too: report it.
- The caller whose computation was overtaken by a change gets the answer it computed; the next
  caller gets a new one.
- Record a change after readers can see it. Recorded before, an answer computed in between would
  be stored with the old content and the new number.
- Values are shared, not copied. Exceptions of `compute` reach the caller, and nothing is stored.
- `ValueError` for a retention that is not above 0 and for `max_entries` below 1.
- Thread-safe, in one process. Computations run outside the lock, and two callers may compute the
  same answer at once.
- The answer to a search depends on every item that the asker could have found, not only on those
  that were read, and on items that are added later. Report a topic that all of them touch, such as
  the collections the asker searched; reporting the hits alone keeps a stale answer.

## Tests

`tests/caching/dependency_validation` compares the answers with direct computation under thousands
of random inserts, updates, moves, deletes and re-creations, and covers changes during a
computation, reads of missing items, forgotten tombstones, separate scopes and threads.
