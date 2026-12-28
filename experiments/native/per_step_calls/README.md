# One native call for each step

`native.per_step_calls`

**An experiment:** correct, but not recommended. See Trade-offs.

## Problem

A pipeline in Python has clear steps: parse, normalise, write. To make it faster, each step is
replaced by a compiled function with the same inputs and outputs. The program keeps its shape, every
step is quicker when measured alone, and the whole gains much less than expected.

## When to use it

- Only one of the steps is slow, and its input and output are Python objects anyway.
- The program needs the numbers between the steps, for example to store or to change them.

## Approach

Three calls: JSON to lists of floats, lists to normalised lists, lists to text. The design shows
what the border costs. Between two calls every number becomes a float object, and the next call
converts it back.

## Baseline implementation

[baseline.py](baseline.py) is the fused function of `native.fused_vectors`: bytes go in, texts come
out, and no number becomes a Python object on the way.

## Optimized implementation

[optimized.py](optimized.py): `vectors_to_text_by_steps(data, normalize=False, decimals=6)` calls
`parse_vectors`, `normalize_vectors` and `format_vectors` of the extension one after the other. If
one of them declines, or the extension is missing, three Python steps start again from the bytes.

## Usage

```python
from experiments.native.per_step_calls import vectors_to_text_by_steps

answer = b'{"items": [{"index": 1, "vector": [0, 2]}, {"index": 0, "vector": [3, 4]}]}'
assert vectors_to_text_by_steps(answer, normalize=True, decimals=1) == ["[0.6,0.8]", "[0.0,1.0]"]
```

Run the example with `velopt demo native.per_step_calls`.

## Benchmark

```bash
velopt bench native.per_step_calls --quick
```

Compares the fused function, three Python steps, and three native calls. All must give the same
text. Without the extension the native calls are skipped, and the fused function runs in Python.

## Time complexity

O(n) in the length of the answer for all variants. The three calls add four conversions for each
number: to an object and back, twice.

## Space complexity

Two complete sets of vectors as lists of float objects, besides the texts. The fused call holds the
numbers of one vector.

## Trade-offs

Why this is not recommended:

- **The conversions at the border eat the gain.** Making and reading millions of float objects is
  the kind of work the compiled code was meant to avoid, and it needs the interpreter lock.
- The steps look independent, but nobody outside the pipeline uses what is between them.
- If the steps must stay separate, pass a buffer (`array("d")`) from one to the next instead of
  lists. See `native.buffer_input`.
- What the design gives in return is flexibility: a step can be replaced or looked into.

## Limitations

- The layout of the answer is that of `velopt.vectors.vectors_to_text`; there is no `dims`.
- `VectorError` for any irregularity, a plain `ValueError` for wrong `decimals`.
- If a late step declines, the work of the earlier ones is lost and Python begins at the start.

## Tests

`tests/experiments/native/per_step_calls` compares the text with the fused function and with the
pure Python function of `velopt.vectors`, on ordinary and irregular answers, with the extension and
without it.
