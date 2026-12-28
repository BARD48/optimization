# Sign bits first, exact scores after

`vectors.binary_rescore`

An experiment: it works, but it is not recommended for pure Python programs.

## Problem

Finding the most similar vectors means a dot product with every stored vector. In pure Python, each of them
walks over hundreds of floats.

## When to use it

- To learn how much of a vector's direction is in its signs, with your own data.
- Perhaps for a few thousand vectors in a program without a database or an index library, if missing some of the
  true neighbours does no harm and their share was measured.

## Approach

Keep one bit for each component: is it positive? The number of different bits (the Hamming distance) between two
vectors is a rough measure of the angle between them. Python computes it for whole vectors with one `^` and one
`bit_count()`. Take a pool of the closest candidates and compute exact scores only for these.

## Baseline implementation

[baseline.py](baseline.py) computes the exact score of every vector and takes the best ones.

## Optimized implementation

[optimized.py](optimized.py):

1. `SignIndex` turns each vector into an integer with one bit for each component.
2. `search` counts the different bits for all vectors and picks the `pool` closest ones.
3. Only these are scored exactly, sorted, and cut to `k`.

## Usage

```python
from experiments.vectors.binary_rescore import SignIndex

index = SignIndex([[1.0, 0.2, -0.1], [-1.0, 0.3, 0.2], [0.9, 0.1, -0.3]])
result = index.search([1.0, 0.1, -0.2], k=2, pool=3)
assert [position for position, _ in result] == [0, 2]
```

| Argument | Meaning |
|---|---|
| `k` | how many neighbours to return |
| `pool` | how many candidates to score exactly; default: ten times `k` |

## Benchmark

```bash
velopt bench vectors.binary_rescore --quick
```

The variants do not return the same neighbours. What is checked is that every score is exact and in order. The share of
the true neighbours found is reported as `recall`; read it together with the time. The index is built outside the
measured time.

## Time complexity

O(n) short steps for n vectors, plus O(pool × d) for the exact scores with d components, against O(n × d) for the
exact scan. Building the index is O(n × d).

## Space complexity

The index adds one bit for each component and the overhead of one integer for each vector. The vectors themselves
must stay in memory for the exact scores.

## Trade-offs

- **Why it is not recommended:** the time is bought with neighbours that are missed, without any sign in the result. How
  many depends on the data, the dimension and the pool, so the pool has to be found by measuring, again after each
  change of the data.
- It still visits every vector. Vector indexes of databases and libraries search a small part of the data, use the same
  bits with processor instructions, and can be tuned and observed.
- Signs say little if the components of all vectors share an offset, or if there are only a few of them.

## Limitations

- Approximate, unless the pool holds all vectors.
- Similarity is the dot product. For the cosine, normalise the vectors first.
- Vectors cannot be added or removed; build a new index.
- `ValueError` for different lengths, `k` below 1 and a pool smaller than `k`.
- Threads can search at the same time. The search is CPU work and does not wait.

## Tests

`tests/experiments/vectors/binary_rescore` proves that a full pool gives the exact result, that each score returned is exact and
in order for any pool, that the pool bounds the number of exact scores, and that a true neighbour can be missed.
