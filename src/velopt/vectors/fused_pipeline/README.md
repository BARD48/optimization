# From a JSON answer to vector text in one pass

`vectors.fused_pipeline`

## Problem

A service answers with a JSON document of numbered vectors. The program parses it, sorts it, cuts
the vectors to the wanted dimension, normalises them and writes each one as text for a database
column. Every step walks over all components again and leaves its own list of lists behind.

## When to use it

- The vectors go from the answer to text, and nothing else reads the numbers on the way.
- Many vectors arrive in one answer, or the program keeps only a part of each vector.
- The text must be reproducible byte for byte: it is compared, hashed or used as a cache key.

## Approach

Take one vector through all steps before the next one starts. Check it in bulk, put its text
directly at its place, and leave the digits of components that are cut off unconverted.

## Baseline implementation

[baseline.py](baseline.py) has one function for each step: `parse`, `order`, `cut`, `unit` and
`write`. Each is readable and correct, and each makes its own pass.

## Optimized implementation

[optimized.py](optimized.py):

1. Parses the document once. With `dims`, a number hook keeps the text of each float, so only the
   kept components are converted.
2. Checks a whole vector at once: the set of its component types, its length, its index.
3. Adds up the squares in one plain loop, from left to right. `sum()` would give other last bits on
   Python 3.12 and later, where it corrects rounding errors.
4. Writes the vector with one `%` template for all its components, from a small cache.
5. Finds a component that is too large by looking for a letter in the finished text.

The docstring of `vectors_to_text` states the exact contract, down to signs and rounding.

## Usage

```python
from velopt.vectors import VectorError, vectors_to_text

answer = b'{"items": [{"index": 1, "vector": [0, 2]}, {"index": 0, "vector": [3, 4]}]}'
assert vectors_to_text(answer, normalize=True, decimals=3) == ["[0.600,0.800]", "[0.000,1.000]"]
assert vectors_to_text(answer, dims=1, decimals=1) == ["[3.0]", "[0.0]"]

try:
    vectors_to_text(b'{"items": [{"index": 0, "vector": [1, "2"]}]}')
except VectorError as error:
    print(error)
```

| Argument | Meaning |
|---|---|
| `data` | the answer, as UTF-8 bytes |
| `dims` | keep this many components; default: all |
| `normalize` | divide by the Euclidean length after the cut; a zero vector stays as it is |
| `decimals` | digits after the point, 1 to 12; default 6 |

Run the example with `velopt demo vectors.fused_pipeline`.

## Benchmark

```bash
velopt bench vectors.fused_pipeline --quick
```

All variants must give the same bytes. The first runs the five steps. The next two exchange a single
step, so that you see what each one brings by itself, and the last is the one pass. Without
`--quick`, the data sets include a single vector, a batch, and a batch that is cut to a quarter.

## Time complexity

O(n) in the length of the answer. Ordering is O(1) for each vector instead of a sort.

## Space complexity

The parsed document and the texts. The baseline also holds further lists of all vectors between its
steps.

## Trade-offs

- Reading decimal digits is the largest part of the work, and both ways do it. The one pass saves
  most when `dims` cuts a large part of each vector off.
- For one or two short vectors the difference is small, and separate steps are easier to change.
- With `dims`, each number waits as a small text until it is converted or dropped, and a text
  takes more memory than a float. The cut saves time and costs memory for a moment.
- The steps are fixed. If the program needs the numbers as well, use the separate techniques of this
  domain.

## Limitations

- The layout is fixed: `items`, `index` and `vector`. All vectors have the same length.
- `VectorError` (a `ValueError`) is raised for any irregularity, and there is no partial result.
  Wrong options are a plain `ValueError`.
- Fixed decimals lose small values: a component below half of the last digit becomes zero.
- The plain sum of squares can overflow for components above about 1e154, which is an error, and
  underflow for very small ones, which then count as a zero vector.
- It does not wait, and threads can share it. On an event loop, give large answers to a thread.

## Tests

`tests/vectors/fused_pipeline` compares the text with the separate steps on random bit patterns,
integers, exponents and signed zeros, checks rounding against exact decimal arithmetic, and tries
every kind of irregular answer and damage at every position.
