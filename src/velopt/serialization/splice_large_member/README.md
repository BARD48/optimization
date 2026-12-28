# Splicing one large array out of a JSON object

`serialization.splice_large_member`

## Problem

A document has a few ordinary members and one array of a million numbers. The general decoder makes a
list of a million float objects, several times the size of the numbers themselves. If the program wants
them packed, it converts the list afterwards, and at that point both are in memory.

## When to use it

- One known top-level member is a very long, flat array of numbers.
- The program works with an `array('d')`, or hands the numbers to a library that takes a buffer.
- The peak of memory matters.

## Approach

Decode the other members as usual. Read the array in slices of its text: each slice, put between
brackets, is a small JSON array of its own. The decoder checks and converts it, the numbers are packed,
and the slice is forgotten.

## Baseline implementation

[baseline.py](baseline.py) calls `json.loads` and then builds the array from the list.

## Optimized implementation

[optimized.py](optimized.py):

1. Walks over the top-level members. The decoder itself finds where each one ends, so a name or a bracket
   inside a string cannot mislead it.
2. At the wanted array, takes the text up to the next closing bracket. A flat array of numbers holds
   neither strings nor brackets, so that is its end.
3. Cuts this text at commas into slices of some ten thousand characters, decodes each with `json.loads`,
   checks the types in bulk and appends the numbers to the array.
4. Gives the whole document to `json.loads` if anything is unusual: another kind of value in the array, a
   top-level name with an escape, or damage.

## Usage

```python
from array import array

from velopt.serialization import loads_spliced

document = loads_spliced('{"unit": "mm", "samples": [0.5, 1, 2.25]}', "samples")
assert document == {"unit": "mm", "samples": array("d", [0.5, 1.0, 2.25])}

mixed = loads_spliced('{"samples": [0.5, null]}', "samples")
assert mixed == {"samples": [0.5, None]}  # not only numbers: an ordinary list
```

Run the example with `velopt demo serialization.splice_large_member`.

## Benchmark

```bash
velopt bench serialization.splice_large_member --quick
```

Compare the peak of memory and the reported size of the numbers. The array must equal the decoded list
number by number.

## Time complexity

O(n), as for the baseline. The digits are converted by the same C code, so the time is about the same or
somewhat longer.

## Space complexity

Eight bytes for each number and one slice. The baseline holds a pointer and a float object for each
number, and the array in addition.

## Trade-offs

- **This does not make decoding faster**, and it can be a little slower. It saves memory. Converting the
  digits is the slow part, and only a specialised reader outside Python can speed that up.
- For small arrays the walk costs more than it saves.
- If the program needs a list in the end, use `json.loads`.
- If you control the format, a binary one avoids decimal text altogether: see `vectors.packed_transport`.

## Limitations

- **The type can differ**: the member is an `array` when it could be packed and a list otherwise. Check it.
- Integers become floats of the same value. If one of them has no equal float, the member stays a list.
- A document that turns out to be unusual late has been read twice.
- Errors are those of `json.loads`, for the same documents. No state is shared between threads, and nothing
  waits.

## Tests

`tests/serialization/splice_large_member` compares the result with `json.loads` for random documents, with
slices of a few characters, for every truncation and for random damage, and covers members that must stay
lists, large integers and special numbers.
