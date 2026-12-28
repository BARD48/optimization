# Parsed file, kept until it changes

`caching.file_identity`

## Problem

A function reads a configuration file, a template or a certificate and builds an object from it at
each call. The file changes once a week. Keeping the object for ever is fast, but then a new file
is only noticed after a restart.

## When to use it

- A file is read often and changed seldom, by somebody else.
- Changes must be seen without a restart and without a signal.
- Parsing, or building the object, costs much more than one `os.stat`.

## Approach

Remember with each object which file it was made from: size, time of modification, file number and
device. Compare them at each call, and parse again if one of them differs.

## Baseline implementation

[baseline.py](baseline.py) parses the file at each call.

## Optimized implementation

[optimized.py](optimized.py):

1. One `os.stat` per call. If the four values are those of the stored object, it is returned.
2. The file number (inode) reveals a file that was replaced by renaming, even if the new one has
   the same size and time.
3. The values are read again **after** parsing. If they changed meanwhile, the object may be a
   mixture of two versions, so the file is parsed again. An error while the file was being changed
   is not taken seriously either.
4. A missing or a broken file raises its own error at each call; nothing is remembered about it.
5. One entry per path, and at most `max_entries` paths.

## Usage

```python
import json
import tempfile
from pathlib import Path
from velopt.caching import cached_by_file


@cached_by_file
def load_config(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


with tempfile.TemporaryDirectory() as folder:
    file = Path(folder, "config.json")
    file.write_text('{"limit": 10}', encoding="utf-8")
    assert load_config(file) is load_config(file)  # parsed once
    file.write_text('{"limit": 200}', encoding="utf-8")
    assert load_config(file) == {"limit": 200}
    load_config.forget(file)
```

With other limits: `cached_by_file(load_config, max_entries=1000)`. For a TLS context, let `parse`
build it from the certificate's path.

## Benchmark

```bash
velopt bench caching.file_identity --quick
```

A JSON file is read many times and replaced once. Both variants must see the same content at each
read; time and the number of times the file was parsed (`parsed`) are compared.

## Time complexity

O(1) per call: one request to the file system. Parsing runs once per version of the file.

## Space complexity

At most `max_entries` objects.

## Trade-offs

- `os.stat` is cheap on a local disk and not so cheap on a network drive. Where a delay is
  acceptable, check only every few seconds.
- If the file is tiny and trivial to parse, nothing is gained.
- An object that depends on several files (a certificate and its key, an include) is only checked
  against the one whose path is given. Make `parse` load one file, and combine the parts outside.

## Limitations

- A file that is changed **in place**, to the same size and within one step of the file system's
  clock, looks unchanged. That step can be milliseconds, and two seconds on FAT. Write a new file
  and rename it: that is always noticed, and readers never see half of it.
- A program that changes a file in place and sets the old time again is not noticed either. Some
  file systems give the number of a deleted file to the next new one, so of two replacements of
  equal size within one step of the clock the second can be missed.
- Every caller gets the same object. Do not change it in place.
- `FileKeepsChanging` (an `OSError`) is raised if the file changed during each attempt.
  `ValueError` for limits below 1.
- Relative paths are resolved at each call, against the current folder.
- Thread-safe. It blocks on the disk; from a coroutine use `asyncio.to_thread`.

## Tests

`tests/caching/file_identity` covers replacement with equal size and time, changes in place, a
file that changes while it is parsed (with a correct and with a failing parser), one that never
stands still, missing and broken files, links that are moved, eviction and threads.
