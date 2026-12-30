# Reduced precision scan

`indexing.reduced_precision_scan`

## Problem

An exact similarity search visits every vector in full precision. If the vectors do not fit in
memory, every query reads all of them from the disk or the network again. If they fit, they take
most of it.

## When to use it

- The vectors are too large to hold in memory, but an eighth of them is not.
- There is a place to read a few exact vectors from by their number: a file, a table, a memory map.
- Missing a neighbour now and then is acceptable, and you can measure how often it happens.

## Approach

Keep one byte for each component, scaled so that the largest component of the vector uses the whole
range. Score all vectors with these copies, take a pool that is wider than the answer, and read
only the pool in full precision. The exact scores decide.

## Baseline implementation

[baseline.py](baseline.py) reads all vectors block by block and scores each of them.

## Optimized implementation

[optimized.py](optimized.py):

1. `add` stores the vector as unsigned bytes, 128 standing for zero, and one scale. Python keeps
   ready-made objects for the numbers of a byte, so reading a row creates none.
2. `search` rounds the query to whole numbers as well. The scan is then integer arithmetic, and the
   shift by 128 is taken off once per row.
3. The `pool` best rows are asked for in one call of `read` and scored exactly.
4. The result is ordered by exact score, equal scores by number.

## Usage

```python
from velopt.indexing import NarrowIndex

stored = [[1.0, 0.0], [0.9, 0.5], [-1.0, 0.2]]  # think of a file


def read(numbers):
    return [stored[number] for number in numbers]


index = NarrowIndex(dimensions=2, read=read)
for vector in stored:
    index.add(vector)
assert index.search([1.0, 1.0], k=2, pool=2) == [(1, 1.4), (0, 1.0)]
```

| Argument | Meaning |
|---|---|
| `k` | how many neighbours to return |
| `pool` | how many are read and scored exactly; default: four times `k`, at least 20 more |

## Benchmark

```bash
velopt bench indexing.reduced_precision_scan --quick
```

Both ways read from the same packed store. The variants may return different neighbours, so what is
checked is that every score is exact and the order right. `recall` is the share of the true
neighbours found; read it together with the time, `vectors_read` and `bytes_held`.

## Time complexity

O(n × d) for n vectors of d components, like the exact scan, but on bytes in memory; only the pool
is read. Adding a vector is O(d).

## Space complexity

n × d bytes and one number per vector. Full precision takes eight times as much.

## Trade-offs

- It still visits every vector. For very many vectors, an index that skips most of them is the
  better tool; the same two steps are often part of it.
- The gain in time comes from reading and unpacking less. For a few hundred short vectors, or if
  all vectors are in memory in full precision anyway, the exact scan is as quick or quicker.
- A larger pool finds more and reads more. Measure the recall with your own vectors, and again when
  the way they are made changes.
- If NumPy is available, its arrays of `int8` or `float16` do the same scan much quicker.

## Limitations

- **A neighbour outside the pool is missed**, and nothing in the answer shows it. If many vectors
  are almost equally good, widen the pool.
- One very large component leaves the others little precision.
- Numbers follow the order of adding. Vectors cannot be removed or replaced; build a new index.
- `ValueError` for a wrong number of components, for NaN, infinite or extremely large ones, for a
  negative `k`, a pool below `k`, and a `read` that returns another number of vectors than asked.
  Exceptions of `read` are passed on.
- Threads may search together, but not while another one adds.

## Tests

`tests/indexing/reduced_precision_scan` proves that a full pool gives the exact answer, that scores
are exact and ordered for every pool, that only the pool is read, that clustered data is found by a
small pool, and the refusal of values that are not finite.
