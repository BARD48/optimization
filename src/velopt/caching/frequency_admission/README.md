# Admission by frequency

`caching.frequency_admission`

## Problem

A cache that takes every new value and drops the least recently used one forgets what is popular as
soon as many other things are asked for once: an export, a crawler, a nightly check. Most of its
places are then held by values that nobody will ask for again.

## When to use it

- Popularity is uneven and fairly steady.
- Many items are asked for only once, all the time or in bursts.
- A miss is clearly more expensive than some microseconds.

## Approach

Count roughly how often each item is asked for, also those that are not in the cache. When the cache
is full, a new value has to beat the one it would replace. Let the counts fade, so that yesterday's
favourites do not stay for ever. A small window at the entrance gives new things a chance.

## Baseline implementation

[baseline.py](baseline.py) takes every value and drops the least recently used one.

## Optimized implementation

[optimized.py](optimized.py):

1. A count-min sketch counts requests in four rows of small numbers. A key has one place in each
   row, and the smallest number is the estimate. Keys that share a place can only make it too high.
2. After ten requests for each place in the cache, all numbers are halved.
3. A new value goes into a window of about a hundredth of the places.
4. The value that leaves the window is compared with the least recently used one of the main part.
   The one with the higher estimate stays; in a tie, the old one.

The places come from a hash of its own with a seed, so equal requests give equal hits in every
process.

## Usage

```python
from velopt.caching import FrequencyCache

cache = FrequencyCache(max_entries=100)


def page(number):
    text = cache.get(number)
    if text is None:
        text = f"page {number}"  # the expensive part
        cache.set(number, text)
    return text


for _ in range(3):
    for number in range(50):
        page(number)
for number in range(1000, 1600):  # somebody walks through the archive
    page(number)
assert all(cache.get(number) is not None for number in range(50))
```

| Argument | Meaning |
|---|---|
| `max_entries` | places in the cache, 2 or more |
| `encode` | turns a key into bytes; needed for keys other than `str`, `bytes` and `int` |
| `seed` | chooses the hash; another one gives slightly different hits |

## Benchmark

```bash
velopt bench caching.frequency_admission --quick
```

Two thirds of the requests follow a skewed popularity, one third are passes over new items. Both
caches have the same number of places and must return the right values. `share_of_hits` is the
point.

## Time complexity

O(1) for each call: a hash and four small numbers for a request, two estimates for a value that
leaves the window. Halving is O(n) once in ten times n requests.

## Space complexity

Beside the entries, 32 to 64 bytes for each place, whatever the number of different keys.

## Trade-offs

- Each call does more work than in a simple cache. If a miss is cheap, or if everything fits, the
  simple one is quicker.
- If popularity changes suddenly, new favourites need some requests to get in. The usual way adapts
  at once.
- For requests without any favourites, both have about the same few hits.
- Values of very different size or cost need another rule: `caching.weighted_cache`,
  `caching.cost_aware_eviction`.

## Limitations

- A value may be gone directly after it was stored. Always use the value at hand, never read it
  back.
- The counts are estimates. In rare cases a value stays because it shares places with a popular one.
- Counts fade with every request, whatever it is for. A pass of some ten requests for each place, in
  which no favourite is asked for, makes them all forgotten, and then the favourites go as well.
- Entries have no maximum age. Add a version to the key if values go out of date.
- A stored `None` cannot be told from a miss unless you pass a `default` of your own.
- `ValueError` for fewer than two places and a seed out of range; `TypeError` for a key that needs
  `encode`. Thread-safe.

## Tests

`tests/caching/frequency_admission` checks the values against the keys on random traces, the bound,
that the sketch never counts too low before it fades, the halving, equal hits in another process,
scans, a change of favourites, and threads.
