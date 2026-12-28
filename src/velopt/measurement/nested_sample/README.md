# Nested sample

`measurement.nested_sample`

## Problem

An evaluation runs on a random 1 % of the documents, then on 5 % because the first result was not
clear, then again next week. Each time other documents are drawn. The results differ, and nobody
knows whether the program or the sample has changed. What was computed for the smaller sample is of
no use for the larger one.

## When to use it

- A sample is enlarged step by step, and earlier results should be used again.
- Runs on different days, machines or programs must look at the same items.
- Requests are sampled in several services, and all of them must choose the same ones.

## Approach

Turn each id into a number with a digest, and keep the ids whose number is below a threshold. The
number belongs to the id, so nothing has to be stored or agreed on except the share and a salt.

## Baseline implementation

[baseline.py](baseline.py) draws a random number for each item.

## Optimized implementation

[optimized.py](optimized.py):

1. Writes the id in an unambiguous form: a letter for its type, then its bytes. `1` and `"1"` are
   different ids.
2. Computes a BLAKE2 digest of 64 bits that begins with the salt and its length.
3. Compares it with `share × 2^64` as whole numbers. 0 keeps nothing and 1 keeps everything.

A larger share means a higher threshold, so its sample contains every smaller one with the same
salt. Another salt gives a sample that has nothing to do with the first.

## Usage

```python
from velopt.measurement import NestedSampler, in_sample

ids = [f"order-{number}" for number in range(1000)]
small = set(NestedSampler(0.02).pick(ids))
large = set(NestedSampler(0.10).pick(ids))
print(len(small), len(large), small <= large)

print(in_sample("order-17", 0.10) == ("order-17" in large))
other = set(NestedSampler(0.10, salt="second study").pick(ids))
print(len(other), "others, in common:", len(other & large))
```

| Name | Meaning |
|---|---|
| `share` | from 0 to 1; about this part of the ids is kept |
| `salt` | names the sample; the same salt gives nested samples |
| `keeps(id)`, `pick(ids)` | ask for one id, or go through many |

## Benchmark

```bash
velopt bench measurement.nested_sample --quick
```

Samples of three sizes are drawn on two days. Each must be as large as its share says, up to
chance. `small_in_large_pct` is the part of the smallest sample that is in the largest,
`same_next_day_pct` the part of the largest that is drawn again.

## Time complexity

O(length of the id) for each id.

## Space complexity

O(1). `pick` does not collect anything.

## Trade-offs

- **It is slower than a random number**, because it computes a digest. That matters only if nearly
  nothing is done with an item.
- The same items are chosen every time. If they are unusual by chance, every run has the same
  bias. Repeat important results with another salt.
- If the ids are only needed once and in one place, `random.sample` is simpler and gives an exact
  number of items.

## Limitations

- The size of the sample varies by chance, as with random numbers.
- An id must stay the same for the same item. A row number that changes with the order does not.
- An id that occurs twice is kept twice or not at all.
- The digest is not a secret. Somebody who can choose ids can choose to be in the sample.
- `ValueError` for a share outside 0 to 1, `TypeError` for ids other than `str`, `bytes` or `int`.
- Safe for threads.

## Tests

`tests/measurement/nested_sample` checks nesting, that shares and parts of the number range are met
as evenly as chance allows, independence of salts, the three types of ids, the ends 0 and 1, and
fixed answers that must be the same on every machine.
