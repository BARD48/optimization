# Parsing a batch of vectors

`vectors.batch_parse`

## Problem

Each vector of an answer is a JSON text of its own, for example one for each row or each line. The program
decodes them one after the other, and checks every component in a Python loop: a number, not a boolean,
finite.

## When to use it

- Many vectors arrive as separate texts, and all of them are needed.
- They must be checked before use, and an error should say which one is wrong.

## Approach

Join the texts into one array and decode it with a single call. Check a vector as a whole: the set of its
component types, then whether all are finite, both in C.

Joining is only allowed if a broken text cannot hide behind its neighbours: `[1` and `2],[3]` give valid
JSON together. The checks make sure of that.

## Baseline implementation

[baseline.py](baseline.py) calls `json.loads` for each text and tests each component.

## Optimized implementation

[optimized.py](optimized.py):

1. Requires that each text begins with `[` and ends with `]`.
2. Decodes all texts as one array and checks each element in bulk. As no element holds a string or a list,
   the brackets around a text belong to elements, so each text holds one vector at least.
3. Compares the number of vectors with the number of texts. If they agree, each text holds exactly one.
4. If anything fails, decodes one by one, to name the position of the fault.

## Usage

```python
from velopt.vectors import parse_vector_batch

vectors = parse_vector_batch(["[0.5, 1]", b"[2e-1, -3]"], count=2, dims=2)
assert vectors == [[0.5, 1.0], [0.2, -3.0]]

try:
    parse_vector_batch(["[1, 2]", "[1, null]"])
except ValueError as error:
    print(error)  # vector 1: a component is not a number
```

| Argument | Meaning |
|---|---|
| `texts` | `str` or UTF-8 `bytes`, one JSON array each |
| `count` | the number of vectors expected |
| `dims` | the number of components expected; default: as many as the first vector has |

Run the example with `velopt demo vectors.batch_parse`.

## Benchmark

```bash
velopt bench vectors.batch_parse --quick
```

The lists of floats must be equal. The data sets differ in the length of the vectors, from three components
to a thousand.

## Time complexity

O(n) in the length of all texts, for both. For a faulty batch, twice of it.

## Space complexity

The joined text is a second copy of the input, and all vectors exist at once. The baseline holds one decoded
vector more than its result.

## Trade-offs

- Converting digits costs the same in both ways. With long vectors, what is saved is the loop over the
  components.
- If the vectors are used one after the other and then dropped, decode them one after the other: it needs
  far less memory.
- If you control the format, one JSON document for the whole batch, or a binary form as in
  `vectors.packed_transport`, needs no joining.

## Limitations

- Every text is one flat array. Objects around the vector are not supported.
- `NaN`, `Infinity` and numbers too large for a float are refused, integers become floats.
- All errors are `ValueError`s, and there is no partial result.
- No shared state: safe in threads. It does not wait.

## Tests

`tests/vectors/batch_parse` compares values and refusals with the baseline, tries all pairs and triples of
broken fragments that could complete each other, and checks positions, counts, lengths and limits.
