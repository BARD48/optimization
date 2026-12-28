# Vectors as text

`vectors.vector_text`

## Problem

Vector columns of databases take text such as `[0.1,0.25]`. The usual code formats each component by itself
and joins the pieces: a thousand small strings for one vector, each with a call of its own.

## When to use it

- Many vectors of the same length are written as text.
- A fixed number of decimals is enough, or the text must read back to exactly the same floats.

## Approach

The `%` operator takes a template and a tuple. Build a template with one place for each component and format
the whole vector with a single operation in C. The template depends only on the length and on the number of
decimals, so it can be kept.

## Baseline implementation

[baseline.py](baseline.py) checks and formats one component at a time and joins the strings.

## Optimized implementation

[optimized.py](optimized.py):

1. Checks the types of all components in one step. Integers and other floats are converted first.
2. Takes the template from a small cache and applies it to the tuple.
3. Looks for the letter `n` in the result. Only `nan` and `inf` contain it, so this one search replaces a check
   of each component.

## Usage

```python
from velopt.vectors import vector_text

assert vector_text([0.1, -2, 1e-07]) == "[0.1,-2.0,1e-07]"
assert vector_text([0.1, -2, 1e-07], decimals=4) == "[0.1000,-2.0000,0.0000]"

try:
    vector_text([1.0, float("inf")])
except ValueError as error:
    print(error)
```

`decimals=None` writes the shortest digits that read back to the same float.

Run the example with `velopt demo vectors.vector_text`.

## Benchmark

```bash
velopt bench vectors.vector_text --quick
```

The texts must be identical. Most data sets write six decimals. `exact` writes the shortest exact digits, and
`short` has vectors of three components.

## Time complexity

O(n) for both, with fewer interpreted steps for each component.

## Space complexity

The text and one tuple. The cache keeps at most 32 templates, each a few bytes for every component.

## Trade-offs

- With `decimals=None`, finding the shortest digits takes nearly all of the time, and the template saves little.
- If vectors come in many different lengths, templates are built again and again.
- Six decimals lose information. Whether that matters depends on the column: a half or single precision
  column rounds anyway.
- A binary protocol or `vectors.packed_transport` avoids text altogether.

## Limitations

- NaN, infinities and integers too large for a float raise `ValueError`; other types, also `bool`, raise
  `TypeError`.
- With `decimals`, very large floats are written in full, with up to 309 digits before the point.
- The function is safe in threads: only the cache of templates is shared. It does not wait.

## Tests

`tests/vectors/vector_text` compares the text with the baseline for random bit patterns, exponents, signed
zeros, integers and subclasses, reads exact texts back bit by bit, and checks refusals and the bound of the
cache.
