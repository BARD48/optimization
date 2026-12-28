# Skip unchanged inputs

`indexing.skip_unchanged`

## Problem

A job converts, indexes or analyses a folder of inputs. It runs again every night, and every night
it does all of the work, although only a few inputs are different.

## When to use it

- The same set of inputs is processed again and again, and few of them change in between.
- Processing an input costs clearly more than reading and hashing it.
- The output of one input does not depend on the other inputs.

## Approach

After an input was processed successfully, write down a digest of its content and of the
processor's version. In the next run, an input with the same digest needs no work. The list of
digests (the manifest) also shows which inputs are gone.

## Baseline implementation

[baseline.py](baseline.py) clears the output and processes everything. It is the definition of the
right result.

## Optimized implementation

[optimized.py](optimized.py):

1. Reads the manifest. If it is missing or its checksum is wrong, the output is cleared and
   everything is processed.
2. Compares digests and sorts the inputs into added, changed, removed and unchanged.
3. Marks everything it is going to touch as "in doubt" and saves the manifest. If the process dies
   now, the next run does these inputs again, even if they changed back in the meantime.
4. Discards the output of removed inputs and processes the new and changed ones. An input gets its
   digest only when its processing succeeded; one that failed stays in doubt.
5. Saves the manifest: a new file, flushed to disk, then renamed over the old one, so a reader sees
   the old manifest or the new one and never half of it.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.indexing import Manifest

output = {}


def process(key, content):
    output[key] = len(content)


with tempfile.TemporaryDirectory() as folder:
    inputs = {"a.txt": b"one", "b.txt": b"three"}
    for _ in range(2):
        manifest = Manifest(Path(folder) / "manifest", version="length-1")
        report = manifest.run(inputs, process, lambda key: output.pop(key, None), output.clear)
    assert report.unchanged == 2 and not report.added
```

Change `version` whenever the processor or one of its settings changes.

## Benchmark

```bash
velopt bench indexing.skip_unchanged --quick
```

Documents are compressed and counted: all of them, those a manifest shows as changed, and a run in
which nothing changed. The outputs are compared, and the number of processed documents is shown.

## Time complexity

O(total bytes) for hashing, plus the processing of what changed. A full run is the processing of
everything.

## Space complexity

One digest of 32 characters and the key for each input, in memory and in the file. With a mapping
that reads lazily, one content is in memory at a time.

## Trade-offs

- Every input is still read. If even that is too much, compare modification time and size first,
  and accept that they can miss a change.
- When most inputs change between runs, hashing and saving come on top of the full work.
- For processing as cheap as hashing there is nothing to gain.
- A changed processor with an unchanged `version` leaves old output in place.

## Limitations

- `process`, `discard` and `clear` must be safe to repeat, because a run that was cut off repeats
  them. `discard` may meet a key whose output does not exist.
- Exceptions of single inputs are returned in `report.failed`; check it. The next run tries them
  again. A `KeyboardInterrupt` ends the run and keeps what was finished.
- `OSError` while reading or writing the manifest is raised, except for a missing file.
- Keys are strings. One run at a time per manifest: there is no lock.
- The checksum finds damage, not forgery. Do not take a manifest from somebody you do not trust.

## Tests

`tests/indexing/skip_unchanged` runs random series of changes, with failures and interruptions at
every point, against a full run, and covers damaged and missing manifests, a new version and a
failing disk.
