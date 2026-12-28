# Admission after several callers

`caching.distinct_requesters`

## Problem

A shared cache stores whatever is computed. One caller who repeats strange requests fills it and
pushes out what everybody needs. And if a result is there, somebody asked for it before: with
private requests, that alone says too much.

## When to use it

- A cache is shared by people who should not learn about each other.
- Callers have an identity that was checked.
- Most of the value of the cache lies in a limited number of requests that many people make.

## Approach

Let a result into the shared cache only after a number of different callers have asked for it within
a period of time. Until then it is computed again, or kept in a cache of that caller alone.

## Baseline implementation

[baseline.py](baseline.py) admits everything at its first use.

## Optimized implementation

[optimized.py](optimized.py):

1. `admit` turns the key, and the key with the caller, into digests made with a random secret. From
   the memory of the process nobody can read who asked, nor test a guess without the secret, nor see
   that the same caller stands behind two keys.
2. For each key it keeps the callers of the last `window` seconds, at most `needed` of them.
3. When `needed` different ones are there, the answer is true.
4. If there are too many keys, one with the fewest callers is forgotten first.

## Usage

```python
from velopt.caching import AdmitAfterDistinct

shared = {}
gate = AdmitAfterDistinct(needed=2, window=600)


def answer(question, caller):
    if question in shared:
        return shared[question]
    result = question.upper()  # the expensive part
    if gate.admit(question, caller):
        shared[question] = result
    return result


answer("when?", "ann")
answer("when?", "ann")
assert not shared
answer("when?", "bob")
assert shared == {"when?": "WHEN?"}
```

| Argument | Meaning |
|---|---|
| `needed` | how many different callers it takes, 2 or more; default 3 |
| `window` | seconds within which they must have asked; default one hour |
| `max_keys` | how many keys are remembered; default 10,000 |

## Benchmark

```bash
velopt bench caching.distinct_requesters --quick
```

Requests for shared and for private questions go through a small shared cache. All answers must be
right. `stored_for_one_caller` counts results that were stored although one caller alone had asked
for them; `computed` shows the price or the gain, depending on the size of the cache.

## Time complexity

O(`needed`) for each call, and three short hashes.

## Space complexity

At most `max_keys` × `needed` digests with a time each.

## Trade-offs

- The first requests for a popular key are all computed. With few callers or a large `needed` the
  cache stays nearly empty.
- If results hold nothing private and the cache is large enough, admit by frequency instead; see
  `caching.frequency_admission`.
- Repeats of a single caller are not served from the shared cache. A small cache of their own can do
  that.

## Limitations

- **It is as good as the identities.** Somebody with three accounts is three callers.
- It reduces what the cache tells, but not to nothing: a quick answer still says that some callers
  have asked.
- Whether a result may be seen by all callers at all is another question; see
  `caching.source_checked_hits`.
- The counts live in one process and are gone after a restart, because the secret is new then.
- A flood of new keys can push out other keys with a single caller, which delays their admission.
- `None` as a caller is never counted. The key can still be admitted already; then the answer is
  true for everybody.
- `ValueError` for `needed` below 2 and limits that are not positive. Thread-safe.

## Tests

`tests/caching/distinct_requesters` compares with a plain list of all requests on random traces, and
covers repeats, the window, unknown callers, the bound under a flood, and that neither keys nor
callers can be found in the object.
