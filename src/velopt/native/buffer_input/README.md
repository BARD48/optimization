# Numbers as a buffer

`native.buffer_input`

## Problem

A compiled function takes a list of floats. Before it can add two of them, it has to ask Python for
each object, check its type and copy its value. For simple arithmetic this conversion is most of the
work.

## When to use it

- Compiled code reads many numbers and does little with each.
- The numbers are kept and used more than once, or are produced in packed form anyway: read from a
  file, received from a socket, unpacked from a message.
- Memory matters: a double in an array takes 8 bytes, a float object in a list about four times that.

## Approach

Keep the numbers in an `array("d")` or another object that offers the buffer protocol. It hands
compiled code a pointer to the doubles, their number and their format. The code checks the
description and then reads the memory directly.

## Baseline implementation

[baseline.py](baseline.py) keeps a list: `sum_of_squares` loops over it in Python, and
`native_from_list` passes it to compiled code, which converts object by object.

## Optimized implementation

[optimized.py](optimized.py):

1. Opens a view of the values. What offers no buffer is an ordinary iterable and is read by Python.
2. Refuses any format but doubles in one dimension. Taking other bytes for doubles would give a
   number, but not an answer.
3. Lets compiled code read the view in place. It declines views with gaps and views whose first
   byte is not aligned for a double; Python reads those, element by element.
4. Releases the view in every case, so that the array can grow again.

## Usage

```python
from array import array

from velopt.native import sum_of_squares

numbers = array("d", [3.0, 4.0, 12.0])
assert sum_of_squares(numbers) == 169.0
assert sum_of_squares(memoryview(numbers)[::2]) == 153.0  # a view with gaps
assert sum_of_squares([3.0, 4.0]) == 25.0  # a list works too, without the advantage
```

Run the example with `velopt demo native.buffer_input`.

## Benchmark

```bash
velopt bench native.buffer_input --quick
```

Compares a list and a buffer, each read by Python and by compiled code. The last variant starts with
a list and packs it in every call, which shows what the conversion costs when it is not done once
and for all. The native variants need the extension.

## Time complexity

O(n) for all variants. With a buffer, the cost for each number is one multiplication and one
addition; with a list, a conversion comes on top.

## Space complexity

O(1) beyond the input. The input itself is smaller as an array than as a list.

## Trade-offs

- **In pure Python a buffer is slower than a list**, because each number becomes a float object when
  it is read. The buffer pays when compiled code reads it.
- If the numbers start as a list and are used once, packing them costs about as much as the
  conversion it avoids.
- An array holds one type of number. `None` for a missing value has no place in it.
- The same idea serves any library that accepts buffers, not only this extension.

## Limitations

- Doubles (`"d"`) in one dimension only. Other formats and shapes raise `ValueError`; values that
  are not numbers raise `TypeError`.
- The interpreter lock is kept while the memory is read, so that no Python thread can change it at
  the same time. Other native code that writes without the lock is not kept out.
- While a call runs, the array cannot be resized by another thread; Python raises `BufferError`
  there.

## Tests

`tests/native/buffer_input` runs with the extension and without it. It compares every bit with a
plain loop for arrays, read-only views, views with gaps and unaligned views, checks that wrong
formats are refused, and that the buffer is free again after success and after an error.
