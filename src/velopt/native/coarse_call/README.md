# One native call for a whole batch

`native.coarse_call`

## Problem

A small inner function was moved to compiled code, and the program hardly got faster. The function is
called once for each short row, and each call checks arguments, opens buffers and builds a result.
That fixed price is higher than the arithmetic it surrounds.

## When to use it

- The compiled function is called very often, and each call does little.
- The items are known in advance, or can be gathered for a moment.
- The items are numbers that fit into one buffer.

## Approach

Move the loop, not only its body, across the border. Python hands over all rows in one buffer and
gets all answers in one list, so the fixed price is paid once.

## Baseline implementation

[baseline.py](baseline.py) cuts the matrix into rows and calls a function for each of them. The
function is `python_row` or, with the extension, `native_row`.

## Optimized implementation

[optimized.py](optimized.py):

- `dot_many(matrix, query)` passes the rows, which stand one after the other in a buffer of doubles,
  and the query in a single call. Both are read where they are.
- `dot_each(rows, query, batch=256)` does the same for rows that arrive one by one: it gathers a
  batch in one array, makes one call, and yields the answers.

The sums run from left to right in plain doubles in both languages, so the numbers do not depend on
whether the extension is there.

## Usage

```python
from array import array

from velopt.native import dot_each, dot_many

matrix = array("d", [1, 2, 3, 4, 5, 6])  # three rows of two numbers
query = array("d", [10, 1])
assert dot_many(matrix, query) == [12.0, 34.0, 56.0]
assert list(dot_each(([1, 2], [3, 4]), query)) == [12.0, 34.0]
```

| Argument | Meaning |
|---|---|
| `matrix` | all rows one after the other: `array("d")`, a `memoryview` of doubles, or floats |
| `query` | one row; its length is the length of a row |
| `rows` | any iterable of rows |
| `batch` | how many rows `dot_each` gathers for one call |

Run the example with `velopt demo native.coarse_call`.

## Benchmark

```bash
velopt bench native.coarse_call --quick
```

Compares a call for each row with one call for all, in Python and in compiled code. In `small`,
`medium` and `large` the rows are short. In `long_rows` they are long, so that the calls weigh
little; it shows where the technique stops to matter. The native variants need the extension.

## Time complexity

O(rows × width) for all variants. What changes is the number of border crossings: one for each row,
or one for each batch.

## Space complexity

The list of answers. `dot_each` holds one batch of rows. The Python path of `dot_many` makes a list
of all numbers first.

## Trade-offs

- With long rows, one call for each row is just as good and simpler.
- `dot_each` delays the first answer until a batch is full. Use a smaller `batch` if each answer is
  waited for.
- One long call cannot be interrupted, and it usually keeps the interpreter lock; see Limitations.
- If the rows are lists of floats, most of the time goes into converting them. Keep numbers in
  buffers from the start; see `native.buffer_input`.
- For large matrices, an array library with vectorised matrix products is faster. It adds in
  another order, so its last bits differ.

## Limitations

- Doubles only. `ValueError` is raised for another format, an empty query, or numbers that do not
  form whole rows; `TypeError` for values that are not numbers.
- While the native function reads buffers that could be written to, it keeps the interpreter lock.
  It releases the lock when both arguments are views of `bytes`, as in
  `memoryview(packed).cast("d")`.
- Overflow follows IEEE 754: a sum can become infinite or NaN without an error.

## Tests

`tests/native/coarse_call` runs with the extension and without it. It compares every bit of the
answers with a plain loop, counts the calls that cross the border, and covers views, lists, empty
input, wrong shapes, wrong formats and rows that arrive one by one.
