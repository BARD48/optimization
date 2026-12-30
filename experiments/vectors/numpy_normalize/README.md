# Normalising lists with NumPy

`vectors.numpy_normalize`

An experiment: it works, but for lists it is not recommended.

## Problem

Vectors are lists of floats, and they have to be scaled to length one. An array library does the arithmetic many
times faster than Python. Is it worth passing the lists through it?

## When to use it

- Only if NumPy is a dependency already and the vectors are, or will stay, arrays. Then normalise them there,
  without lists.

## Approach

Convert all vectors to one array, normalise the rows in a few operations, and convert the array back to lists.

## Baseline implementation

[baseline.py](baseline.py) is the recommended way for lists: `math.hypot` and a list comprehension, as in
`vectors.normalize_batch`.

## Optimized implementation

[optimized.py](optimized.py):

1. Makes an array and refuses what is not a table of numbers.
2. Divides each row by its largest component, so that the squares stay in range, and then by its length.
3. Makes lists of the result.

NumPy is imported when the function is first called.

## Usage

```python
from importlib.util import find_spec
from math import isclose

from experiments.vectors.numpy_normalize import normalize_with_numpy

if find_spec("numpy"):
    row, zeros = normalize_with_numpy([[3.0, 4.0], [0.0, 0.0]])
    assert isclose(row[0], 0.6) and isclose(row[1], 0.8)
    assert zeros == [0.0, 0.0]
```

Compare the result with a tolerance: its last digits are not always those of other methods.

## Benchmark

```bash
velopt bench vectors.numpy_normalize --quick
```

The second variant takes and returns lists, as the first one does. The third one starts and ends with an array
and shows what the arithmetic alone costs. All are compared within a relative tolerance of 1e-12.

## Time complexity

O(n) for all variants. For lists, the two conversions are most of the work.

## Space complexity

An array of all vectors in addition to both lists. The baseline handles one vector at a time.

## Trade-offs

- **Why it is not recommended:** each float of the lists is read and wrapped again by the conversions, so most of
  what the arithmetic saves is spent on them. What is left does not justify a large dependency.
- The sum is formed in another order, which depends on the version and the processor. Texts, hashes or tests
  that compare exact digits will differ.
- The first call loads the library, which takes far longer than normalising a small batch.
- With arrays on both sides, it is the right tool.

## Limitations

- Needs NumPy; without it, the call raises `ImportError`.
- All vectors have the same length. NaN, infinities, `bool`, strings and integers beyond 64 bits raise
  `ValueError`.
- Vectors of zeros stay zeros.
- Safe in threads. It does not wait.

## Tests

`tests/experiments/vectors/numpy_normalize` compares the result with the baseline within the tolerance, for random and
extreme vectors, and covers zeros, empty input and refusals. They are skipped without NumPy.
