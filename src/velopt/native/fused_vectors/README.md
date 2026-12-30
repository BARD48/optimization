# A JSON answer to vector text in one native call

`native.fused_vectors`

## Problem

A service answers with numbered vectors in JSON, and the program needs each of them as normalised,
fixed-decimal text, for example for a database column. In Python every component becomes a float
object and then a piece of text, and all of that work holds the interpreter lock.

## When to use it

- The numbers are not needed as Python objects between the answer and the text.
- Answers are large or many, and several threads handle them.
- The text must be byte for byte the same on every machine, with and without the extension.

## Approach

Cross the border between Python and compiled code twice, once with the bytes and once with the
finished strings. In between, one vector after the other is read, cut, normalised and written into
memory that Python never looks at.

## Baseline implementation

[baseline.py](baseline.py) has a function for each step: `parse`, `cut`, `unit`, and the writing at
the end. Each makes its own pass and its own lists.

## Optimized implementation

[optimized.py](optimized.py) calls the compiled function, which:

1. checks the whole document while it steps through it, and reads the numbers of `items` on the way;
2. rounds each number correctly to the nearest double, and adds the squares from left to right
   without fused multiply-add, as the Python loop does;
3. writes fixed decimals with integer arithmetic on the exact binary value, so that halves go to the
   even neighbour as in Python's `format`;
4. puts each text at its index.

If it meets anything irregular, it returns nothing. The Python path then reads the same bytes and
either answers or raises the `VectorError`.

## Usage

```python
from velopt.native import VectorError, vectors_to_text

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

Run the example with `velopt demo native.fused_vectors`.

## Benchmark

```bash
velopt bench native.fused_vectors --quick
```

Compares the separate steps, the one Python pass of `velopt.vectors`, and the native call; the texts
must be equal. Without `--quick`, the data sets include a single vector, a batch, and a batch cut to
a quarter of its components. Without the extension the native variant is skipped.

## Time complexity

O(n) in the length of the answer, for all variants.

## Space complexity

The native call holds the numbers of one vector and the texts. The texts exist twice for a moment,
while they become Python strings. The Python paths hold the parsed document as well.

## Trade-offs

- Without the extension, `velopt.vectors.vectors_to_text` is the better choice: it is the same
  contract and a quicker Python path when `dims` cuts a lot.
- An irregular answer costs both paths, because the native one gives up and Python starts again.
- For one very short vector the calls weigh as much as the work.
- If the program needs the numbers as well, parse them once and use the separate techniques of
  `velopt.vectors`. Handing the numbers back and forth costs more than it saves; see the experiment
  `native.per_step_calls`.

## Limitations

- The layout is fixed: `items`, `index` and `vector`. All vectors have the same length.
- `VectorError` (a `ValueError`) is raised for any irregularity; there is no partial result.
- Left to the Python path, with the same answer: names that are repeated in an object, an index
  written `-0`, more than 200 levels of nesting, integers of more than 640 digits.
- The plain sum of squares overflows for components above about 1e154, which is an error.
- Thread-safe. A native call cannot be interrupted. A panic inside it counts as declined; a crash of
  native code would end the process.

## Tests

`tests/native/fused_vectors` runs with the extension and without it. It compares the text with
Python's own arithmetic and `format` on random bit patterns, exact halves, integers, exponents and
signed zeros, and every kind of irregular answer, every prefix and every changed byte with the pure
Python function of `velopt.vectors`.
