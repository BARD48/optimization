# Capacity from slot time

`measurement.slot_time_capacity`

## Problem

A change makes requests a tenth faster. Can the service now take a tenth more of them? The latency
at low load cannot tell: most of it is spent where nothing is scarce, and it varies more from run to
run than the change is worth. A load test tells, but only in a full copy of the system.

## When to use it

- Something with a fixed number of slots limits the service: connections, workers, licences,
  graphics cards.
- The effect of a change on the possible load has to be known without a load test for each version.
- There are several such resources, and nobody knows which one is the limit.

## Approach

Record for how long each request *holds* a slot. The number of slots divided by the mean time is the
most the resource can serve. The resource with the smallest such ceiling is the limit; time saved
elsewhere does not raise it.

## Baseline implementation

[baseline.py](baseline.py) divides the number of requests at a time by the mean latency.

## Optimized implementation

[optimized.py](optimized.py):

1. `HeldSlots.holding(resource)` adds the time from getting a slot to giving it back. Waiting for
   the slot is not part of it.
2. `capacity_from_slots` leaves out requests from the warm-up, when caches are cold.
3. It takes the mean time per request for each resource, over all requests, also those that held
   nothing.
4. `slots / time` is the ceiling of a resource. The smallest is `per_second`, its name `limiting`.

## Usage

```python
import threading
import time

from velopt.measurement import HeldSlots, capacity_from_slots

pool = threading.BoundedSemaphore(4)
records = []


def handle(number):
    request = HeldSlots(started=time.perf_counter())
    records.append(request)
    with pool, request.holding("connection"):  # first the slot, then the clock
        time.sleep(0.002)
    sum(range(1000))  # work without a connection does not count


for number in range(40):
    handle(number)

found = capacity_from_slots(records, {"connection": 4})
print(f"each request holds a {found.limiting} for {found.held['connection'] * 1000:.1f} ms")
print(f"at most {found.per_second:.0f} requests a second")
```

## Benchmark

```bash
velopt bench measurement.slot_time_capacity --quick
```

Made-up services are observed at low load and then saturated in a simulation. Services that do
nothing outside of their slot must get the same prediction from both ways; `mean_error_pct` is the
error for the others.

## Time complexity

O(requests × resources).

## Space complexity

O(requests).

## Trade-offs

- It is a ceiling, not a promise. Close to it the queues become long; plan for less.
- A load test finds limits nobody thought of. Do one now and then, and use this in between.
- If a processor is the limit, measure processor time per request in the same way: a core is a slot.

## Limitations

- **Held time can grow under load**, when the resource itself becomes slower with more users. The
  ceiling is then too high. Record at a load near the real one as well.
- Only resources that were recorded are seen. If the prediction is far above what a load test shows,
  something else is the limit.
- The mix of requests must be that of real use. More large requests mean fewer in all.
- A slot that is held while waiting for another resource is held: that is a reason to give it back
  first.
- `per_second` is `None` with too few requests or if nothing was held. `ValueError` for a resource
  whose number of slots is not given and for negative times.
- `HeldSlots` belongs to one request. In async code its block may contain `await`.

## Tests

`tests/measurement/slot_time_capacity` compares ceilings with the throughput of a saturated
simulation, for one and for several resources, and covers the warm-up, requests without a slot, the
recorder with a made-up clock, and wrong figures.
