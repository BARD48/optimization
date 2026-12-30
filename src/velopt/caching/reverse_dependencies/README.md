# Dropping dependents at the change

`caching.reverse_dependencies`

## Problem

Cached values are made from many sources. To be sure that none has changed, each hit compares the
versions of all of them. With many hits and few changes, nearly all of this work finds nothing.

## When to use it

- Values are read much more often than their sources change.
- Every change passes through this process, or is announced to it.
- A value depends on more than a few sources.

If changes can only be looked up and are not announced, check at the hits instead:
`caching.dependency_validation`.

## Approach

Turn the relation round. While a value is made, note its sources, and note for each source which
values were made from it. A change follows this map and drops exactly those. A hit needs no check.

## Baseline implementation

[baseline.py](baseline.py) stores the version of each source with the value and compares them at
every hit.

## Optimized implementation

[optimized.py](optimized.py):

1. A computation reports its sources to a `SourceLog`, each one before reading it.
2. The value is stored together with them, and its key is entered under each source.
3. `changed(source)` drops the values under that source.
4. If a value goes, for whatever reason, it is taken out of both directions, so neither can grow
   without the other.
5. If a source changes while a value is being made from it, the value is marked, returned to its
   caller, and not stored.

## Usage

```python
from velopt.caching import DependentsIndex

prices = {"pump": 12, "hose": 3}
cache = DependentsIndex()


def total(log):
    for name in ("pump", "hose"):
        log.on(name)
    return prices["pump"] + prices["hose"]


assert cache.get("total", total) == 15
prices["pump"] = 14
assert cache.changed("pump") == 1
assert cache.get("total", total) == 17
```

| Argument | Meaning |
|---|---|
| `max_entries` | the least recently used value goes first; default 10,000 |
| `max_sources` | values with more sources are not kept; default 1000 |

## Benchmark

```bash
velopt bench caching.reverse_dependencies --quick
```

Pages of 25 parts are read often, and one part changes for every two hundred reads. Each answer is
compared, and both ways compute equally often. `versions_compared` is the work done at the hits.

## Time complexity

O(1) for a hit, instead of O(s) for s sources. O(s) more for a miss. A change costs O(d × s) for the
d values made from it.

## Space complexity

O(e × s) for e entries, about twice what the usual way keeps for its versions.

## Trade-offs

- If sources change about as often as values are read, dropping and noting cost more than checking.
- A source that everything depends on drops everything at once. All values are then made again at
  the same time.
- With few sources for each value, comparing them is as quick as a lookup.

## Limitations

- **A change that is not reported is never noticed.** With several processes each one needs to be
  told, for example by a message; a lost message leaves an old value in place. A maximum age as a
  second line of defence helps.
- Report a change after it is visible, and a source before it is read. The other order leaves a gap.
- For a value that depends on a set, such as "all orders of a customer", report the set as a source
  and call `changed` for it when something is added.
- A value made from another cached value must report the sources of that one too.
- Callers that miss at the same time all compute.
- `ValueError` for limits below 1. An exception of the computation is passed on and stores nothing.
  Thread-safe.

## Tests

`tests/caching/reverse_dependencies` compares with a computation without a cache on random traces,
checks after every step that both directions hold the same pairs, and covers changes during a
computation, eviction, replacement, removal, the limits, errors and threads.
