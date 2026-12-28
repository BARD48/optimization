# Capped presence

`measurement.capped_presence`

## Problem

"How many users are active?" is answered with a set of user names and the time they were last seen. The
set is a list of people that nobody meant to keep, it ends up in dumps and logs, and it grows with every
visitor, so an attack with made-up names can fill the memory.

## When to use it

- The number of different active users, addresses or sessions is shown or used, not who they are.
- The identities are personal data, or come from outside in any number.
- Above some number "at least that many" is good enough.

## Approach

Keep a short keyed digest in place of the name, with a key that lives only a little longer than the
window. Stop adding at a cap and say so in the answer.

## Baseline implementation

[baseline.py](baseline.py) keeps a dictionary from the name to the time it was last seen.

## Optimized implementation

[optimized.py](optimized.py):

1. `seen` computes a BLAKE2b digest of 16 bytes with a random key and adds it to a set, unless the set
   is full.
2. Two sets are filled at the same time, each with a key of its own. The younger one begins one window
   after the older one. The answer comes from the older one and covers between one and two windows.
   With a single set the count would fall to zero each time a new window begins.
3. When the younger set is a window old, the older one is dropped together with its key. Digests of two
   sets cannot be linked, and without the key a dump cannot be compared with a list of names.
4. `presence()` returns the count, whether it is exact, and how many seconds it covers.

## Usage

```python
from velopt.measurement import PresenceCounter

counter = PresenceCounter(window=300, cap=10_000)
for user in ["ann", "ben", "ann", "eve"]:
    counter.seen(user)

presence = counter.presence()
print(presence.count, presence.exact, presence.covers)
print(f"active users: {presence}")  # "at least 10000" when full
```

## Benchmark

```bash
velopt bench measurement.capped_presence --quick
```

Users come back three times each. Compare the memory, and `names_kept`. In the large data set there are
more users than the cap, and the answer is a lower limit.

## Time complexity

O(1) for each visit: two digests. O(1) for the count; the usual way looks at all names.

## Space complexity

O(cap). The usual way needs O(all users since the start).

## Trade-offs

- **Each visit is slower than putting a name into a dictionary.** It pays where the memory or the names
  matter, not the microseconds.
- Below the cap it does not save memory either: it holds two sets of digests, which can be larger than
  one dictionary of short names. The bound is what counts, not the size on a quiet day.
- With few and trusted users a dictionary that is cleaned now and then is simpler, and tells who.
- For counts far above the cap with an error of a few percent, use a sketch such as HyperLogLog.
- The window is not exact. Somebody who left between one and two windows ago is still counted;
  `covers` says how far back the answer reaches.

## Limitations

- A process that is dumped while it runs holds the present keys as well as the digests. Names that can be
  guessed could then be checked against them, for up to two windows.
- Old digests are dropped by the next call, not by a timer. If nobody calls, they stay.
- Each process has keys of its own, so the counts of several processes cannot be added without counting
  shared users twice.
- After `cap` different users the answer is "at least", until the full set has been dropped.
- `ValueError` for a window that is not above 0 or a cap below 1, `TypeError` for an identity that is
  neither text nor bytes. Safe for threads and tasks.

## Tests

`tests/measurement/capped_presence` compares random traffic with an exact count on a clock of its own,
and covers the cap, the turn of windows, long silences, text and bytes, threads, and looks through all
objects of a counter for a name.
