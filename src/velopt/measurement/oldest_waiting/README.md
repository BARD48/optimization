# Age of the oldest waiting item

`measurement.oldest_waiting`

## Problem

A queue is watched by its length. A long queue may be perfectly healthy, if it moves. A queue with one
item in it looks healthy too, although nobody has touched that item for an hour. The length says how
much work there is, not whether it is being done.

## When to use it

- Work waits for a worker, a slot, a lock or a batch, and an alarm should tell "slow" from "stuck".
- Items leave out of order: cancelled, given up, taken by priority.
- The figure is read often, by a health check or a metric.

## Approach

Report the age of the item that has waited longest. Items arrive in the order of time, so a list in the
order of arrival is sorted already, and the oldest is always the first.

## Baseline implementation

[baseline.py](baseline.py) keeps arrival times in a dictionary. Its length is at hand; for the oldest it
compares all items.

## Optimized implementation

[optimized.py](optimized.py) keeps the items in an `OrderedDict`, which is a linked list with an index:

1. `add` appends at the end, `remove` unlinks an item wherever it stands.
2. `oldest` looks at the first entry only.
3. With no item the age is `None`. Zero would claim that something has just arrived.

A plain dictionary keeps the order as well, but not the speed: after many removals at the front it has
to step over all the places they left before it finds its first entry.

## Usage

```python
from velopt.measurement import OldestWaiting

waiting = OldestWaiting()
waiting.add("job 1")
waiting.add("job 2")

key, age = waiting.oldest()
print(len(waiting), key, age)

print("waited", waiting.remove("job 1"))  # when a worker takes it
waiting.remove("job 2")
print(waiting.age())  # None: nothing waits
```

A health check can then say: unhealthy if the age is not `None` and above five minutes.

## Benchmark

```bash
velopt bench measurement.oldest_waiting --quick
```

Items arrive, most leave from the front and some from the middle, and after each step the oldest is
asked for. Both variants must name the same item and age each time.

## Time complexity

O(1) for `add`, `remove` and `oldest`. Looking at all items is O(n) for each question.

## Space complexity

O(n) for n waiting items. An `OrderedDict` needs about twice the memory of a dictionary.

## Trade-offs

- For a few dozen items, or a question once a minute, looking at all of them is as good.
- If items leave strictly in order, a `deque` of arrival times is enough.
- One old item shows itself here and hides in an average. For the typical wait, record what `remove`
  returns in a histogram, such as [wait_histogram](../wait_histogram/README.md).

## Limitations

- Ages start with `add` on this process's clock. Items that waited before a restart look new; add them
  again and compare with the stored time, or use [durations_from_events](../durations_from_events/README.md).
- An item that is put back into the queue starts at zero. To keep its age, leave it in until it is done.
- An item that is never removed becomes the oldest and stays it. Remove it in a `finally`.
- `ValueError` if a key is waiting already. Removing an unknown key returns `None`.
- Safe for threads and for tasks.
- Work that waits out the delay before a retry cannot run yet, and its age would look like a stuck
  queue. Count it apart: `add` it to the queue of work that could run when its delay is over, and keep
  delayed work in a second `OldestWaiting`.

## Tests

`tests/measurement/oldest_waiting` compares random traffic with a search through all items, and covers
removal at both ends and in the middle, empty queues, keys that come back, removals from many threads,
and counts the steps to the first entry after many removals.
