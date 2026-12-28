# Snap a parameter to a few values

`caching.parameter_snapping`

## Problem

A cache only helps if the same key comes back. If one part of the key is a number that clients
choose freely, a width in pixels, a radius, a point in time, nearly every request is new, and the
cache fills with results that differ by almost nothing.

## When to use it

- Results for neighbouring values are interchangeable: a slightly larger picture is scaled by the
  browser, a slightly larger radius is filtered by the caller.
- Results are expensive to make, or many of them are stored.
- You decide which values are offered.

## Approach

Before the cache is asked, replace the value by one of a few fixed ones, usually the next larger.
Use the replaced value for the key **and** for the computation.

## Baseline implementation

[baseline.py](baseline.py) uses the exact value as the key.

## Optimized implementation

[optimized.py](optimized.py): `snap(value, allowed, never_smaller=True)` finds the place of the
value among the allowed ones with a binary search. By default it returns the smallest allowed
value that is not below the one asked for, so nothing is ever too small. With
`never_smaller=False` it returns the nearest one. The function is monotonic: whoever asks for more
never gets less.

**This is an approximation.** The caller gets a result for another value than the one asked for,
at most one step away. If that matters, tell the caller which value was used.

## Usage

```python
from functools import lru_cache
from velopt.caching import snap

WIDTHS = (320, 640, 960, 1280)


@lru_cache(maxsize=1000)
def render(page, width):
    return f"page {page} in {width} pixels"


def picture(page, wanted):
    return render(page, snap(min(wanted, WIDTHS[-1]), WIDTHS))


assert picture(1, 500) == picture(1, 601) == "page 1 in 640 pixels"
assert render.cache_info().misses == 1
```

`min(...)` is the caller's decision here: a wish above the largest width gets the largest one.
Without it, `snap` raises `ValueError`.

## Benchmark

```bash
velopt bench caching.parameter_snapping --quick
```

Clients ask for pictures in random widths. The results are **not** equal, by design. The benchmark
checks instead that every client got exactly the next larger one of the four allowed widths. Time
and the number of pictures made (`rendered`) are compared.

## Time complexity

O(k) for k allowed values: the search is O(log k), checking their order is linear. k is small.

## Space complexity

None of its own. The cache behind it holds at most k results where it held one per different
value.

## Trade-offs

- Each result is up to one step larger than needed, so it takes more work and more bytes than the
  exact one. With few requests, or if values repeat anyway, that is a loss.
- More steps mean better fitting results and fewer hits. Steps that grow by a constant factor keep
  the relative error equal.
- Not for values where the exact number is part of the answer, such as prices, dates in reports or
  limits.

## Limitations

- `ValueError` for a value above the largest allowed one (with `never_smaller`), for `NaN`, and
  for allowed values that are empty or not strictly ascending.
- Negative values and floats work; "never smaller" then means not further to the left on the
  number line.
- Pure function, thread-safe.

## Tests

`tests/caching/parameter_snapping` checks the defining properties on thousands of random values by
comparison with a plain search: never smaller, nearest, monotonic, unchanged when applied twice;
and all wrong arguments.
