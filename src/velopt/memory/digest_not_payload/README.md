# Digest instead of payload

`memory.digest_not_payload`

## Problem

To notice that a message, a request or a document came before, a program keeps every one it has
seen, or their full text, in a set. The set grows with the size of the payloads, although its only
question is "the same or not?".

## When to use it

- Detecting repeats in imports, webhooks, retried requests, crawled pages.
- The payloads are larger than a few dozen bytes, and nobody needs them again.

## Approach

Keep a cryptographic digest of fixed size for each payload. Two different payloads with the same
digest are so unlikely that it need not be handled. Take the digest over an encoding that cannot
confuse two different values.

## Baseline implementation

[baseline.py](baseline.py) keeps the sorted JSON text of each payload in a set.

## Optimized implementation

[optimized.py](optimized.py):

- `canonical_digest(value)` encodes nested plain data with a mark for each type and a length in front
  of everything variable, and returns a BLAKE2b digest. The order of dictionary keys does not count.
  `1`, `1.0`, `True` and `"1"` are four different values.
- `SeenDigests` keeps the digests. `add(payload)` says whether it is new. With `max_entries` it
  forgets what has not been seen for the longest time.

## Usage

```python
from velopt.memory import SeenDigests

seen = SeenDigests(max_entries=100_000)
for message in ({"id": 1, "to": "a"}, {"to": "a", "id": 1}, {"id": "1", "to": "a"}):
    print(message, "new" if seen.add(message) else "repeat")
```

Run the example with `velopt demo memory.digest_not_payload`.

## Benchmark

```bash
velopt bench memory.digest_not_payload --quick
```

A stream of messages with repeats is checked. Both variants must find the same repeats, and
`held_bytes` is what they keep for that.

## Time complexity

O(size of the payload) for each `add`, as with the text. Keys of dictionaries are sorted.

## Space complexity

One digest and one table entry for each payload, whatever its size; with `max_entries` constant.

## Trade-offs

- Encoding nested data runs in Python. For payloads made of very many small values, serialising
  with a C library and hashing that is quicker. For large texts the hash decides.
- If you need the payload again, for example to answer a repeat with the first result, keep it in a
  cache.
- With `max_entries`, a repeat of something forgotten counts as new. Size it for the time in which
  repeats arrive.
- If the payload has a trustworthy id of its own, remember that and skip the hashing.

## Limitations

- Plain types only: `None`, `bool`, `int`, `float`, `str`, `bytes`, `list`, `tuple`, `dict`. Others,
  subclasses included, raise `TypeError`: a date has to be converted by you, in one agreed way.
- Floats are compared by their bits, so `0.0` and `-0.0` differ, and a NaN equals itself.
- The digest is not a signature. Someone who knows a payload can compute it.
- Data nested deeper than Python's recursion limit raises `RecursionError`.
- `add` is one atomic step between threads. For several processes, keep the digests in a shared
  store with a unique key.

## Tests

`tests/memory/digest_not_payload` checks that values which look alike stay apart, that the order of
keys does not matter, that random data gives the same repeats as the full payloads, and the bound,
threads and a digest that must stay the same between runs.
