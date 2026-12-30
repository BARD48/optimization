# Decoding JSON without its numbers

`serialization.skip_numbers`

## Problem

A program needs the structure or the strings of a document: which entries exist, what they are
called, whether a flag is set. The document also carries thousands of numbers, and the decoder turns
each of them into an object that nobody reads.

## When to use it

- The numbers are a large part of the document, and the program does not look at them.
- Several members are needed, or a nested one. For one top-level member, see
  `serialization.extract_field`.

## Approach

The standard decoder can call a hook for each number. Give it a C function that returns a constant:
the grammar is still checked, and no digits are converted.

## Baseline implementation

[baseline.py](baseline.py) calls `json.loads` and ignores the numbers.

## Optimized implementation

[optimized.py](optimized.py) passes the `get` method of an empty dictionary as `parse_float` and
`parse_int`. It returns `None` for any text, without a Python function call for each number.

`json.loads` refuses integers with more digits than Python's limit, and a hook that does not convert
would let them pass. So the text is probed at a few places, one limit apart; if a run of digits may
be too long, integers go through a careful hook that calls `int`.

## Usage

```python
from velopt.serialization import loads_without_numbers

document = '{"name": "run 7", "samples": [0.25, 1e3, 4], "done": true}'
assert loads_without_numbers(document) == {
    "name": "run 7",
    "samples": [None, None, None],
    "done": True,
}
```

`data` is a `str`, or `bytes` in any encoding that `json.loads` detects.

Run the example with `velopt demo serialization.skip_numbers`.

## Benchmark

```bash
velopt bench serialization.skip_numbers --quick
```

The two results are compared after the numbers of the first one are replaced by `None`. The data set
`text` has few numbers and shows the case where little is saved.

## Time complexity

O(n) in the length of the document, like the baseline, with a smaller constant for each number.

## Space complexity

Lists keep their length, but all their places refer to the same `None`. The baseline holds one
object for each number.

## Trade-offs

- With mostly strings in the document, there is little to gain.
- The result must not travel far: other code may take the placeholders for real `null`s.
- If you need one number after all, decode the whole document, or that member, in the usual way.

## Limitations

- **Numbers are lost.** A number and a `null` cannot be told apart in the result.
- `NaN` and `Infinity`, which JSON does not know but Python's decoder accepts, still arrive as
  floats.
- The errors are those of `json.loads`: `ValueError` and its subclasses, and `RecursionError` for very
  deep nesting.
- It shares no changing state, so threads can use it at the same time. It does not wait.

## Tests

`tests/serialization/skip_numbers` compares structure, strings and errors with `json.loads` for random
documents, random damage, other encodings, and integers around Python's digit limit.
