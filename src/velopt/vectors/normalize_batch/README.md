# Normalising a batch of vectors

`vectors.normalize_batch`

## Problem

Vectors are scaled to length one before they are stored or compared. In pure Python, the loop that adds up
the squares takes one interpreted step for each component, and it is as long as the vector.

## When to use it

- Vectors are lists of floats, and they are not in an array library already.
- The program should not depend on one for this step alone.
- Components may be very large or very small.

## Approach

`math.hypot` accepts any number of arguments. One call computes the length in C, without overflow and with
an error below one unit in the last place. Only the division is left as a list comprehension.

## Baseline implementation

[baseline.py](baseline.py) adds up the squares in a loop and takes the square root.

## Optimized implementation

[optimized.py](optimized.py):

1. Computes the length with `math.hypot(*vector)`.
2. If it is an ordinary float, divides each component by it. This one comparison also catches NaN,
   infinities, zeros and lengths outside the normal range.
3. Only then looks more closely: refuses what is not finite, keeps or refuses zeros, and shifts the
   exponents of extreme vectors before it computes the length again.

`math.sumprod` (Python 3.12) also computes the sum of squares in one call, but that sum can overflow or
vanish, and `hypot` exists on every supported version.

## Usage

```python
from velopt.vectors import normalize, normalize_batch

assert normalize([3.0, 4.0]) == [0.6, 0.8]
assert normalize([0.0, 0.0]) == [0.0, 0.0]
assert normalize_batch([[2.0, 0.0], [0.0, -5.0]]) == [[1.0, 0.0], [0.0, -1.0]]

try:
    normalize_batch([[1.0, 0.0], [0.0, 0.0]], zero="error")
except ValueError as error:
    print(error)  # vector 1: a vector of length zero has no direction
```

| Argument | Meaning |
|---|---|
| `zero` | `"keep"` returns a vector of zeros as it is, `"error"` refuses it |
| `same_length` | in a batch, refuse vectors of different lengths; default `True` |

Run the example with `velopt demo vectors.normalize_batch`.

## Benchmark

```bash
velopt bench vectors.normalize_batch --quick
```

The results are compared with a relative tolerance of 1e-12, because each way of adding rounds differently
in the last places. The data set `short` has vectors of three components.

## Time complexity

O(n) in the number of components for both; the interpreted part is one pass instead of two.

## Space complexity

The result, and the arguments of one call for the longest vector.

## Trade-offs

- For vectors of two or three components, the call and the checks weigh as much as the loop.
- If the data already is an array of an array library, normalise it there. Converting lists only for this
  step costs a good part of the gain; see the experiment `vectors.numpy_normalize`.
- If the result must agree bit by bit with a program that adds the squares from left to right, use such a
  loop: `vectors.fused_pipeline` does.

## Limitations

- Results can differ from the baseline in the last bits.
- NaN, infinities and integers too large for a float raise `ValueError`; other types raise `TypeError`.
- The input is not changed, and the result shares nothing with it.
- Pure functions, safe in threads. They do not wait.

## Tests

`tests/vectors/normalize_batch` compares the components with a calculation in 60 decimal digits, for random
and for extreme vectors down to the smallest float, and covers zeros, integers, different lengths and
errors with positions.
