# Promote what somebody waits for

`concurrency.promote_awaited`

## Problem

A queue is full of bulk work: previews of all pages, summaries of all documents. A person opens one
of those pages. The work on it is in the queue already, so the new request is recognized as a
duplicate and ignored. That is right, because the work must not be done twice, and wrong, because
the person now waits for everything that stands before it.

## When to use it

- The same work can be asked for in bulk and by somebody who waits for the result.
- Work is identified by a key, and doing it once is enough for all who ask.
- The queue is in your process.

## Approach

A second request says something new about an entry: that somebody is waiting. So it moves the entry
from the bulk class to the awaited class, which is served first. The key stays unique, so the work
is done once, and everything else keeps its order.

## Baseline implementation

[baseline.py](baseline.py): a queue that is unique by key and ignores a second request.

## Optimized implementation

[optimized.py](optimized.py) has an `OrderedDict` for each of the two classes and a set of the keys
that are being worked on:

1. `add` returns what came of the request: `added`, `promoted`, `waiting` or `running`.
2. A promoted entry becomes the last of the awaited ones, not the first of all. People who wait are
   served in the order in which they came.
3. `pop` takes from the awaited class first, and marks the key as running until `done(key)`. A
   request in that time joins the running work.

## Usage

```python
from velopt.concurrency import PromotingQueue

queue = PromotingQueue()
for page in range(1000):
    queue.add(page, f"preview of page {page}")

print(queue.add(900, "", awaited=True))  # promoted

while len(queue):
    page, task = queue.pop()
    try:
        if page == 900:
            print(task)
            break
    finally:
        queue.done(page)
```

Keep the results, or a future for each key, in a table of your own; every caller looks there. Run
the example with `velopt demo concurrency.promote_awaited`.

## Benchmark

```bash
velopt bench concurrency.promote_awaited --quick
```

Bulk work on many keys, with requests for some of them in between. Results and the number of runs
must be equal. Waits are counted in finished entries, from a request to its result.

## Time complexity

O(1) for all methods, as in the baseline.

## Space complexity

O(entries that wait + keys that are running).

## Trade-offs

- If most entries are awaited, there is nothing to overtake, and the order is first in, first out.
- **The awaited class has strict priority.** If people alone keep the workers busy, bulk work stands
  still. Limit the awaited share (`PriorityLimiter` in this package) if that can happen.
- Work that must be repeated because its input has changed needs a key that contains the version.
  Otherwise a request during the run joins the outdated work.

## Limitations

- For a stored queue with delayed retries: promotion should raise the lane and the priority but
  keep the retry delay, or a failing job is retried at once by everyone who asks for it. Wake the
  workers of the new lane. This queue has no delays and wakes nobody.
- `done` must follow every `pop`, also after an error: use `try` and `finally`. A key that is never
  done is answered with `running` for ever.
- An entry keeps the item of its first request; the items of later ones are ignored.
- Nobody is moved back when the waiting person leaves.
- Not thread-safe: one event loop, or a lock around each call. `pop` does not wait; it raises
  `IndexError` when the queue is empty.

## Tests

`tests/concurrency/promote_awaited` compares all answers and the order with a simple model under
random load and with the plain queue, and checks that promotion keeps the other entries in order,
that a key runs once for many waiters, and that nothing is kept of finished keys.
