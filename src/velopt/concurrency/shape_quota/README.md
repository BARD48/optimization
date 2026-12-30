# Quota by shape

`concurrency.shape_quota`

## Problem

An exploration has a budget of pages or items. Somewhere there is a generator of endless similar
ones: a calendar, a filter, a session number in the address. Each is new, so the budget goes to
them and the rest is never reached.

## When to use it

- Addresses or keys are discovered while exploring, and some sources make them without end.
- Items of the same structure are worth much less after the first few hundred.

`best_first_budget` decides what to visit first and `duplicate_addresses` joins different
spellings of one page; this one stops many different pages of one kind from using up the budget.

To close a shape by what its pages hold and not by their number, see
`concurrency.distinct_yield`.

## Approach

Reduce every address to its shape, and admit only a limited number for each shape, besides limits
on depth and on repeated path segments.

## Baseline implementation

[baseline.py](baseline.py) admits addresses until one total budget is spent.

## Optimized implementation

[optimized.py](optimized.py): `shape_of` replaces numbers and identifiers in the path and drops
parameter values. `ShapeQuota.admit` returns a `Verdict` with the shape and the reason of a
refusal. Only `max_shapes` shapes are tracked by name; later ones share one allowance.

## Usage

```python
from velopt.concurrency import ShapeQuota

quota = ShapeQuota(per_shape=2)
pages = [quota.admit(f"https://example.org/item/{number}") for number in range(5)]
assert [page.allowed for page in pages] == [True, True, False, False, False]
assert pages[-1].reason == "shape quota"
```

## Benchmark

```bash
velopt bench concurrency.shape_quota --quick
```

A made-up site with articles and filtered views that multiply without end, explored with the same total budget. The
pages of each kind that were reached are reported.

## Time complexity

O(length of the address) per call.

## Space complexity

O(`max_shapes`) counters.

## Trade-offs

- A real collection of one shape (all articles) is cut at `per_shape`: set it generously.
- Variable parts that are words, such as slugs, are not recognised; give your own `shape`.
- With no generator on the site the quota only costs the shape computation.

## Limitations

- Raises `ValueError` for limits below 1.
- The same address counts each time it is asked: deduplicate first.
- Thread-safe; a custom `shape` must be deterministic and thread-safe itself.

## Tests

`tests/concurrency/shape_quota` covers shapes, quotas, depth and repetition, the total budget, a
full shape table, odd addresses and concurrent callers.
