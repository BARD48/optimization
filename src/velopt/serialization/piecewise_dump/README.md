# Writing a JSON array in pieces

`serialization.piecewise_dump`

## Problem

An export of many rows is collected in a list, turned into one string, and then into bytes. For a moment
all three are in memory, although the file could take the rows as they come.

## When to use it

- Many rows go to a file, a pipe or a response body as one JSON array.
- They come from a generator, such as a database cursor.
- Memory is the limit, or several exports run at the same time.

## Approach

Take a batch of rows, let the C encoder write the batch as a list, drop its brackets, and put the
separator in between. A call for each batch, not for each row, keeps the encoder's speed.

## Baseline implementation

[baseline.py](baseline.py) is `json.dumps(list(items)).encode()` and one `write`.

## Optimized implementation

[optimized.py](optimized.py):

1. Reads `batch` items, encodes them together and writes the bytes. Then it takes the next ones.
2. Takes the separator from the encoder, so that the result has the same bytes as one call of
   `json.dumps`.
3. For a path, writes to a new file in the same folder and renames it at the end. After an error, that
   file is removed and an older export is still there.

## Usage

```python
import io
import json
import tempfile
from pathlib import Path

from velopt.serialization import write_json_array

rows = ({"id": number, "square": number**2} for number in range(1000))
file = io.BytesIO()
size = write_json_array(file, rows)
assert size == len(file.getvalue()) and len(json.loads(file.getvalue())) == 1000

with tempfile.TemporaryDirectory() as folder:
    write_json_array(Path(folder, "rows.json"), [1, 2, 3], separators=(",", ":"))
    assert Path(folder, "rows.json").read_text() == "[1,2,3]"
```

| Argument | Meaning |
|---|---|
| `target` | a path, or a binary file object |
| `items` | any iterable |
| `batch` | how many items to hold and to encode together; default 256 |
| `ensure_ascii`, `separators`, `sort_keys`, `default` | as in `json.dumps` |

Run the example with `velopt demo serialization.piecewise_dump`.

## Benchmark

```bash
velopt bench serialization.piecewise_dump --quick
```

Compare the peak of memory. The bytes of both ways are compared by their hash, and the largest single
write is reported. Rows come from a generator in both cases.

## Time complexity

O(n), as for the baseline. The time is about the same.

## Space complexity

O(batch) items and their text, where the baseline holds all items, the text and the bytes.

## Trade-offs

- If the rows are already in a list, only the text and the bytes are saved.
- A batch of one makes an encoder call for each item, which is slower. Very large batches bring the memory
  back.
- If the reader can take one JSON document per line, that format is simpler to write and to read in
  pieces.

## Limitations

- One flat array. `indent` is not offered.
- With a file object, an error leaves a part of the array in it. Only the path variant cleans up.
- The new file has the default permissions of new files, not those of the file it replaces. If the program
  is killed, a file ending in `.part` can remain.
- On Windows, a file that another program holds open cannot be replaced; the error is raised and the new
  file removed.
- It blocks. In async code, call it in a thread. Two threads may write to the same path: the last one to
  finish wins, and the file is complete in any case.

## Tests

`tests/serialization/piecewise_dump` compares the bytes with `json.dumps` for sizes around the batch and
all options, checks that a generator is read batch by batch, and breaks the source, the encoder and the
file to see that nothing is left behind.
