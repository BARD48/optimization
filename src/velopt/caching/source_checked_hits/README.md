# Hits checked against the sources

`caching.source_checked_hits`

## Problem

A result was built from sources that not everybody may read. In a shared cache it reaches people who
must not see it. With the caller in the key nothing leaks at first, but nothing is shared either,
and a right that was taken away goes on to work until the entry is gone.

## When to use it

- Computing is expensive, and many callers with similar rights ask for the same things.
- Rights can be checked for many sources at once and much more cheaply than the result is made.

## Approach

Store with each result which sources it was built from. Before it is given to somebody, check that
this person may read all of them now. Store also which sources were held back when it was built: a
person who may read more must not get the poorer result.

## Baseline implementation

[baseline.py](baseline.py) puts the caller into the key.

## Optimized implementation

[optimized.py](optimized.py):

1. A computation gets a `SourceReads`. It names the sources it would like to use, and
   `readable` returns those that the caller may read. Both groups are recorded.
2. A lookup collects the sources of all results stored for the key and asks `may_read` once.
3. A result fits if all sources used are allowed and none of those held back is.
4. If none fits, the result is computed and stored next to the others. A key has a few variants at
   most, one for each combination of rights that was asked for lately.

## Usage

```python
from velopt.caching import GuardedCache

readers = {"plan": {"ann", "bob"}, "budget": {"ann"}}


def may_read(caller, sources):
    return [source for source in sources if caller in readers.get(source, ())]


def report(reads):
    return " + ".join(reads.readable(["plan", "budget"]))


cache = GuardedCache(may_read)
assert cache.get("report", "ann", report) == "plan + budget"
assert cache.get("report", "bob", report) == "plan"
readers["budget"].remove("ann")
assert cache.get("report", "ann", report) == "plan"  # taken from the cache, as bob's was
```

| Argument | Meaning |
|---|---|
| `may_read(caller, sources)` | returns the sources this caller may read now; unknown ones left out |
| `max_keys` | the least recently used key goes first; default 10,000 |
| `variants` | results kept for one key; default 4 |
| `max_sources` | results with more sources are not kept; default 200 |

## Benchmark

```bash
velopt bench caching.source_checked_hits --quick
```

Callers from four groups ask for reports of twelve sources, some of them restricted. Each caller
must get the same answer from both caches. `computed` counts the reports that were made.

## Time complexity

A hit costs one call of `may_read` for the sources of the key's results, at most
`variants` × `max_sources` of them. A miss costs that and the computation.

## Space complexity

O(`max_keys` × `variants`) results with the names of their sources, independent of the number of
callers.

## Trade-offs

- Every hit pays for a check. If that takes a call to a distant service, a cheap computation is
  better repeated.
- If everybody has rights of their own, nothing can be shared, and each lookup checks in vain.
- If there are a few known groups with fixed rights, put the group into the key instead.

## Limitations

- **The computation must be honest.** A source it reads without asking `readable` is not checked. A
  hint such as "2 results hidden" tells about sources that were held back.
- The cache checks rights, not content. If sources change, put a version into the key or into the
  names of the sources, or call `forget`.
- Callers are not told why something was computed again, but a hit is quicker than a miss. Who can
  measure that may learn that a similar person has asked before.
- `may_read` must fail with an exception if it cannot decide. That exception reaches the caller, and
  no stored result is handed out.
- A right that changes between the check and the return is seen at the next lookup.
- `ValueError` for limits below 1. Thread-safe. Callers that miss at the same time all compute.

## Tests

`tests/caching/source_checked_hits` compares with an uncached computation while random rights are
given and taken, and covers unknown sources, callers with more and with fewer rights, the size of a
check, the bounds, errors of both functions, and threads.
