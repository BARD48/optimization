# Cache that checks what it stores and returns

`caching.validated_entries`

## Problem

A cache repeats what it was given. If a source answers with an empty text because of a hiccup, the
empty text is served until the entry ends, although a second attempt would have worked. The same
goes for a stored result that was good and no longer is: a link that has expired, a file that was
deleted.

## When to use it

- Bad results come back as ordinary values: empty, truncated, "please try again", a wrong format.
- A stored result refers to something that can disappear.
- You can tell a usable result from an unusable one with a cheap check.

## Approach

Ask two questions. Before writing: is this worth keeping? After reading: can this still be used? A
"no", or a check that fails, leads to a new computation.

## Baseline implementation

[baseline.py](baseline.py) stores every result and returns it from then on.

## Optimized implementation

[optimized.py](optimized.py):

1. `useful(value)` runs before a result is stored. A refused result still goes to the caller who
   computed it, but the next caller tries again. What was stored before stays.
2. `valid(value)` runs at each read. An invalid entry counts as a miss and is removed, unless
   another thread has replaced it meanwhile.
3. A check that raises counts as "no" and is counted in `check_errors`, so a broken check shows
   itself in the counters and does not break the callers.
4. The number of entries is bounded; the least recently used one goes first.

## Usage

```python
from velopt.caching import ValidatedCache

cache = ValidatedCache(
    useful=lambda answer: answer["status"] == "done" and bool(answer["text"]),
    max_entries=500,
)
answers = iter([{"status": "busy", "text": ""}, {"status": "done", "text": "42"}])

first = cache.get_or_compute("question", lambda: next(answers))
second = cache.get_or_compute("question", lambda: next(answers))
third = cache.get_or_compute("question", lambda: next(answers))
assert first["status"] == "busy"  # returned, but not stored
assert second["text"] == third["text"] == "42"
print(cache.stats())
```

## Benchmark

```bash
velopt bench caching.validated_entries --quick
```

Some questions get an empty answer at the first attempt. All other answers must be equal;
`empty_answers` counts how often callers got nothing.

## Time complexity

O(1) per access plus the cost of the checks: `valid` at each hit, `useful` once per new result.

## Space complexity

At most `max_entries` results.

## Trade-offs

- Each hit pays for `valid`. Keep it cheaper than the computation by far, or leave it out.
- If a question never has a useful result, it is computed each time. Where "nothing" is the
  correct answer, let `useful` accept it, or see [negative_cache](../negative_cache/README.md).
- A source that signals failure with an exception needs none of this: an exception is never
  stored.

## Limitations

- The cache is as good as the checks. It cannot see that a plausible result is wrong.
- There is no expiry by time; `valid` can compare a time stored in the result.
- A result can become invalid between the check and its use.
- A refused result does not remove an older one of the same key, because that one was useful.
- Two callers that miss at the same time both compute.
- Exceptions of `compute` reach the caller. `ValueError` if `max_entries` is below 1.
- Thread-safe. Checks and computation run outside the lock, possibly several at a time.

## Tests

`tests/caching/validated_entries` covers refused and expired results, checks that raise, `None` as
a value, replacement by another thread during a check, eviction, exact counters and many threads.
