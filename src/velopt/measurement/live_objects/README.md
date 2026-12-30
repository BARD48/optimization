# Live objects

`measurement.live_objects`

## Problem

"Open sessions" goes up when a session starts and down when it is closed. An exception, a timeout or
a forgotten branch drops a session without closing it, and the number is too high from then on.
After some days nobody knows whether it shows a leak or a mistake in counting.

## When to use it

- Gauges for sessions, connections, jobs or buffers inside one process.
- In a soak test: does the number of these objects return to its start?
- When you suspect a leak and want to look at the objects that are still there.

## Approach

Do not count events. Hold a weak reference to each object: it does not keep the object alive, and
Python reports when the object ends, however that happened.

## Baseline implementation

[baseline.py](baseline.py) adds one when an object is opened and takes one away when it is closed.

## Optimized implementation

[optimized.py](optimized.py):

1. `track(item)` stores a weak reference under the identity of the object and returns the object.
2. When the object ends, Python calls the gauge, which removes that entry.
3. `count` is the number of entries. `alive()` returns the objects, to see who they are.
4. There is no lock. The garbage collector can end objects in the middle of any method, and a lock
   would then wait for itself. Single steps on a dictionary are safe between threads.

## Usage

```python
from velopt.measurement import LiveGauge


class Session:
    pass


sessions = LiveGauge[Session]()
kept = sessions.track(Session())
dropped = sessions.track(Session())
print(sessions.count)

del dropped
print(sessions.count, sessions.alive() == [kept])
```

## Benchmark

```bash
velopt bench measurement.live_objects --quick
```

First every object is closed, and both must show the same counts. Then one in a hundred is dropped
without a close: `drift` is how far the count is from the objects that really exist.

## Time complexity

O(1) to track an object, to notice its end and to read `count`. O(n) for `alive()`.

## Space complexity

One weak reference, a small callback and one dictionary entry for each living object.

## Trade-offs

- It costs more per object than adding one. Track sessions and buffers, not every small value.
- It shows what exists, not what is open. A closed session that a list still holds is counted, which
  is often what you want to know.
- `weakref.WeakSet` is similar, but it needs hashable objects and counts equal ones once.

## Limitations

- Objects in reference cycles count until the garbage collector finds them. In a test, call
  `gc.collect()` before you read.
- Numbers, strings, tuples, plain lists and dicts cannot be referenced weakly, nor can classes with
  `__slots__` that do not list `__weakref__`: `track` raises `TypeError`. Track the object that owns
  them.
- One process only.
- `alive()` returns ordinary references. As long as you keep the list, nothing in it can end.

## Tests

`tests/measurement/live_objects` follows random histories next to a plain list, checks that objects
end exactly as early as without the gauge, that cycles vanish after a collection, that equal and
unhashable objects are told apart, and that many threads leave an exact count.
