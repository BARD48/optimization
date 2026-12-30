# Converting only the kept components

`vectors.convert_kept_only`

## Problem

Vectors are stored as JSON text with three thousand components, and the program works with the first few
hundred. `json.loads` converts all of them to floats, which is the expensive part of reading, and the slice
afterwards throws most of them away.

## When to use it

- Only a prefix of each vector is used, as with models that support shorter vectors.
- The vectors come as text and are read often.

## Approach

`json` can pass the digits of each float to a hook. A hook that keeps them as bytes costs little. The decoder
still checks the whole text, and only the digits of the kept components are converted.

## Baseline implementation

[baseline.py](baseline.py) decodes the array, checks it, and cuts it.

## Optimized implementation

[optimized.py](optimized.py):

1. Decodes with `parse_float=str.encode`: each float arrives as `bytes`. A string in the array would be a
   `str`, so it cannot pass for a number.
2. Checks the types of all components in one step, and their number.
3. Converts the first `dims` components with `float`, which gives the same bits as the decoder would.

## Usage

```python
from velopt.vectors import parse_prefix

assert parse_prefix("[0.25, 1, -3e-1, 7.5, 8.125]", 3) == [0.25, 1.0, -0.3]

try:
    parse_prefix("[0.25, 1, 0.5.5]", 1)  # the fault is in the part that is cut off
except ValueError as error:
    print(error)
```

Run the example with `velopt demo vectors.convert_kept_only`.

## Benchmark

```bash
velopt bench vectors.convert_kept_only --quick
```

The floats must be equal. The data set `all kept` cuts nothing off and shows the cost of the detour.

## Time complexity

O(n) in the length of the text for both, but the conversion takes place for `dims` components only.

## Space complexity

The digits of all components, as small byte strings. **For a moment that is more than the floats would
take.** The result holds `dims` floats.

## Trade-offs

- If most components are kept, the detour over the digits gains nothing or costs a little.
- The best cut is made before the text is written: let the service or the database return the short vector.
- For a whole answer that ends as text again, `vectors.fused_pipeline` does the same on the way.

## Limitations

- One flat array for each text.
- Components that are cut off must be well-formed numbers, but one that is too large for a float is not
  noticed there.
- `ValueError` for malformed text, other types, `NaN`, infinities and too few components. `RecursionError`
  for very deep nesting.
- The prefix is not scaled to length one again: see `vectors.truncate`.
- No state is shared, so threads can use it. It does not wait.

## Tests

`tests/vectors/convert_kept_only` compares the bits of random floats, integers and signed zeros with the
baseline, tries malformed numbers in the kept and in the discarded part, and counts the conversions.
