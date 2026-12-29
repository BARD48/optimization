# Stop where nothing new comes

`concurrency.distinct_yield`

## Problem

During a crawl, a listing or a search over parameters, one family of addresses returns the same few
contents under ever new names. A fixed quota for each family either wastes much on such a family or
cuts a rich one.

## When to use it

- Addresses are discovered in families, and some families repeat themselves.
- The content can be compared: a digest of what counts in it.
- How many different contents a family holds is not known before.

Related: `concurrency.shape_quota` gives each shape a fixed share, which also bounds a family whose
contents all differ. `concurrency.no_progress_stop` ends a whole search after rounds without
anything new; this one closes one family and goes on with the others. `io.duplicate_addresses`
learns which parameters change nothing and recognises an address before it is fetched; this one
needs no rule about the parameters.

## Approach

Group items by the shape of their address. For each shape, count the fetched items and the
different content digests. After a minimum of samples, close the shape when the share of new
contents among the latest ones is below a limit. Keep what was found, and let one probe through now
and then.

## Baseline implementation

[baseline.py](baseline.py) admits a fixed number of items of each shape.

## Optimized implementation

[optimized.py](optimized.py), `DistinctYield`:

1. `admit` answers from the state of the shape; `record` takes the content.
2. A shape closes when `min_samples` are recorded and fewer than `min_new_share` of the last
   `window` were new.
3. While closed, every `probe_every`-th request is a probe, and with `probe_after` also one after
   that time. A probe with new content opens the shape.
4. Items on their way when a shape closed still count, and can open it if they bring enough.
5. Memory is bounded by `max_shapes` and `max_digests`.

## Usage

```python
from velopt.concurrency import DistinctYield

gate = DistinctYield(window=10, min_samples=20)
fetched = 0
for number in range(1000):
    verdict = gate.admit(f"https://example.org/view?sort={number}")
    if verdict.allowed:
        fetched += 1
        gate.record(verdict, b"the same list")
print(fetched, gate.closed())
```

## Benchmark

```bash
velopt bench concurrency.distinct_yield --quick
```

A made-up site. Compare `fetched` and `distinct_contents` together: where a rich family is larger
than the quota, more is fetched and more is found. `no_repeats` has nothing to save. The case in
which this loses, a family that repeats one notice before it starts, is in the tests.

## Time complexity

O(length of the address + length of the content) for each item; the window is summed in
O(`window`).

## Space complexity

O(`max_shapes` * (`max_digests` + `window`)).

## Trade-offs

- **It can lose contents.** A family with a long run of repeats is closed, although new ones would
  come later, and probes see only a sample of what follows.
- A rich family has no upper limit here. Add a total budget, or `shape_quota` with a generous share.
- A trap whose pages differ in a time stamp or a counter looks rich. Digest only what counts.

## Limitations

- What closes depends on the order of the results: the same contents in clumps can close a shape,
  spread out they do not. The number of different contents does not depend on the order.
- A family with more than `max_digests` different contents counts further unknown ones as new. So
  a family that cycles through more than that is never closed.
- Shapes beyond `max_shapes` are not watched and always admitted. Endless new shapes are not
  bounded by this; `shape_quota` bounds them.
- Items that are never recorded (failed fetches) do not count. A family that only fails is never
  closed.
- A probe that brings an old content leaves the shape closed. A family that wakes up with mostly
  old contents needs many probes.
- Raises `ValueError` for limits out of range. Thread-safe; many items may be admitted before the
  first is recorded, and all of them are fetched.

## Tests

`tests/concurrency/distinct_yield` covers closing, the window and minimum, probes by count and by
time, items in flight, both memory bounds, shapes, concurrent callers, and the loss on a late
family.
