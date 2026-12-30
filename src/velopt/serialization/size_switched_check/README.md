# Check small inputs whole, large ones as a stream

`serialization.size_switched_check`

## Problem

An upload of JSON lines has to be checked before it is accepted. Reading it whole is simple, and one
file of several gigabytes takes the process down. Reading it line by line is safe, and slower for
the many small files. Two code paths would solve that, but they tend to disagree: one accepts an
empty line, the other counts columns differently.

## When to use it

- Most inputs are small, a few are very large, and both come through the same door.
- The caller needs to know the exact line and column of the first error.

## Approach

Choose by size, and give the quick way only half a voice: it may say that everything is valid. If it
cannot say that, the careful way reads the input again and gives the verdict.

## Baseline implementation

[baseline.py](baseline.py) reads the file, splits it and parses line by line, whatever the size.

## Optimized implementation

[optimized.py](optimized.py):

1. Ask the file for its size. Up to `whole_below` bytes it is small.
2. A small input is parsed in one call, as an array of its lines. Between the lines stands a random
   marker as an element of its own. If the array has a marker at every second place and no other
   elements than expected, there was exactly one value in each line. Lines that are only valid
   together, such as `[1` and `2]`, move a marker.
3. In every other case the input is read from the beginning, line by line, up to the first error. An
   error in a small input therefore gets its position from the same code as in a large one.
4. `check` sees each value once and in order in both ways, so it may count or remember.

## Usage

```python
import io

from velopt.serialization import check_lines

upload = io.BytesIO(b'{"id": 1}\n{"id": }\n')
verdict = check_lines(upload)
if not verdict.ok:
    print(f"line {verdict.line}, column {verdict.column}: {verdict.error}")

ids = set()
verdict = check_lines(
    io.BytesIO(b'{"id": 1}\n{"id": 1}\n'),
    check=lambda row: "id used twice" if row["id"] in ids else ids.add(row["id"]),
)
print(verdict)
```

Run the example with `velopt demo serialization.size_switched_check`.

## Benchmark

```bash
velopt bench serialization.size_switched_check --quick
```

Below the switch compare the time of `switched` with the two others, above it the memory.

## Time complexity

O(n) for n bytes. A small input with an error is parsed up to twice.

## Space complexity

Up to `whole_below`: the input and all its values. Above: one line at a time, at most `max_line`.

## Trade-offs

- For a large input the gain is a bound on the memory. Choose this for the bound, not for speed.
- `whole_below` also limits the memory of one check for small inputs, and values can take several
  times the size of their text. With many checks at once, lower it.
- Where an expensive second pass matters only for inputs with a certain marker, a cheap scan of
  the bytes for it can show that the pass is not needed. The scan must not be able to miss: in
  JSON a character of a string can also be written as a `\u` escape.
- If only large files arrive, or if a few milliseconds do not matter, use the stream alone
  (`whole_below=0`): it is the simpler half.

## Limitations

- The file must be seekable and must not change during the check. For a socket, write it to a
  temporary file first.
- JSON as Python reads it, without `NaN` and `Infinity`: a key may occur twice, and the depth and
  the number of digits have the limits of the interpreter. Messages come from Python's parser and
  can differ between versions.
- An error in the first line of a file does not show whether later lines are good: the check stops.
- It checks and forgets. If the values are needed anyway, load them instead.
- It blocks while it reads and parses. In async code call it with `asyncio.to_thread`.

## Tests

`tests/serialization/size_switched_check` asks for every verdict four times, with the switch at,
just below and far from the size of the input, over good lines, seventeen kinds of bad ones at
several places, and random files that are compared with a plain parser.
