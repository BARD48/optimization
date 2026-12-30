# Bulkheads

`concurrency.bulkheads`

## Problem

All outgoing calls share one pool of slots. Then one dependency becomes slow, or its quota is used
up. Its calls keep their slots for a long time, new ones come, and after a while they hold every
slot there is. Calls to healthy dependencies time out without having been sent.

## When to use it

- One process calls several services, databases or hosts that can fail apart from each other.
- The number of calls in total has to be bounded as well: sockets, memory, a proxy.

## Approach

Give each dependency a share of the slots that it cannot exceed, under one total for all. A ship
does the same with its hull: a hole fills one compartment.

## Baseline implementation

[baseline.py](baseline.py) is one semaphore for all calls.

## Optimized implementation

[optimized.py](optimized.py):

1. A call first takes a slot of its dependency, of which there are `share`.
2. Then it awaits `ready()`, if given. That is the place to wait for the dependency's own quota.
3. Last it takes one of the `total` shared slots, and the call begins.
4. The order matters. Whoever waits in step 1 or 2 holds nothing that others need. The other way
   round, calls that wait for a sick dependency would hold shared slots.
5. A dependency has an entry only while it is used, and at most `max_dependencies` are in use.

Choose the shares so that the total is larger than the shares of all dependencies that may well be
sick at the same time.

## Usage

```python
import asyncio

from velopt.concurrency import Bulkheads

limits = Bulkheads(total=20, share=8, shares={"reports": 3})


async def fetch(service):
    async with asyncio.timeout(2):
        async with limits.slot(service):
            await asyncio.sleep(0.01)  # the call
            return service


async def main():
    print(await asyncio.gather(*(fetch(name) for name in ("prices", "stock", "reports"))))
    print(limits.in_use())


asyncio.run(main())
```

## Benchmark

```bash
velopt bench concurrency.bulkheads --quick
```

Simulated calls to two quick dependencies and one that is slow and has a quota. Compare how long
calls to the quick ones wait, and when all calls are done.

## Time complexity

O(1) for each call. `running` and `in_use` are O(dependencies in use).

## Space complexity

O(dependencies in use + waiting calls).

## Trade-offs

- A dependency cannot use more than its share even if everything else is idle. Its calls may take
  longer than with one pool; that is the price of the protection.
- With a single dependency, a semaphore does the same.
- The line of a hanging dependency still grows. Give its calls a time limit, stop asking for a while
  with `reliability.cooldown`, or refuse at once with `concurrency.in_flight_per_key`.

## Limitations

- Do not nest slots. A call that holds one and waits for another can block itself and others.
- `ready` occupies the dependency's own slot while it waits, by design.
- The limits are those of one process and one event loop. Not thread-safe.
- Errors, time limits and cancellation give both slots back and are passed on.
- `TooManyDependencies` if the bound is exceeded: use the name of a service as the key, not a URL or
  a user. `ValueError` for shares outside of 1 to `total`.

## Tests

`tests/concurrency/bulkheads` runs in simulated time and covers the total and the shares under
load, a hanging dependency, a wait for a quota, order, errors, leaving at each of the four points by
cancellation and time limit, random cancellations and the bound on dependencies.
