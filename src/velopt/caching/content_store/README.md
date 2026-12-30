# Results on disk, found by content

`caching.content_store`

## Problem

A long job converts many documents. It stops after most of them, a crash or a new release, and the
next run starts from zero. Writing results to files helps, until a crash leaves half a file that
is taken for a result, or a changed setting keeps returning results made with the old one.

## When to use it

- Each step takes much longer than reading a file, and its result is bytes or can be written as
  bytes.
- The result depends only on the input, the settings and the code.
- Runs are repeated or interrupted, or several processes work on overlapping inputs.

## Approach

Name each result after a digest of everything it depends on. Write files so that a reader never
sees half of one, and check each file when it is read. Treat every problem with the disk as "not
cached".

## Baseline implementation

[baseline.py](baseline.py) has two: `Recompute` starts over each time, and `PlainFiles` writes one
file per input, named after the content alone.

## Optimized implementation

[optimized.py](optimized.py):

1. The key is a SHA-256 of the code's version, all settings as sorted JSON with their length in
   front, and the content. Whatever changes gets a new name; nothing has to be invalidated.
2. `put` writes to a temporary file with a unique name in the same folder and renames it with
   `os.replace`. Writers of the same key do not disturb each other.
3. A file starts with a fixed text and a checksum of its data. If they do not match, the entry is
   a miss and is written again.
4. `prune` deletes entries past `max_age`, then the oldest until the folder meets `max_bytes`, and
   temporary files that a crashed writer left behind. `put` calls it from time to time.
5. Links are not followed, and a key can only be 64 hexadecimal digits, so nothing outside the
   folder is read or deleted.

## Usage

```python
import tempfile
from velopt.caching import ContentStore

with tempfile.TemporaryDirectory() as folder:  # in real use a folder that stays
    store = ContentStore(folder, "thumbnails", version="3", max_bytes=500_000_000)

    def convert():
        return b"the expensive result"

    first = store.get_or_compute(b"the input", {"width": 200}, convert)
    again = store.get_or_compute(b"the input", {"width": 200}, lambda: b"never called")
    assert first == again

    key = store.key(b"the input", {"width": 400})
    assert store.get(key) is None
    assert store.put(key, b"a larger one")
    store.prune()
```

## Benchmark

```bash
velopt bench caching.content_store --quick
```

The timed part is the second run of a job over unchanged documents. Results must be equal byte for
byte.

## Time complexity

O(size of the content) to make the key and O(size of the result) to read and check it. `prune` is
O(n log n) for n files.

## Space complexity

At most `max_bytes` per namespace, plus an eighth of it for each writer between two rounds of
pruning. A result is held in memory as a whole.

## Trade-offs

- Work that takes less time than hashing the input and reading a file gets slower.
- Compared with plain files, each read also computes a checksum and asks for the file's status.
  This is the price for never returning a damaged result.
- A setting that is left out of `settings` leads to wrong hits. When in doubt, pass it.
- Changing `version` makes all old entries useless at once; they are deleted when they are old or
  when space is needed.

## Limitations

- Reads return `None`, and writes `False`, for every `OSError`: a full disk, missing rights, a
  folder that is a link. The work is done, only its reuse is lost. Nothing is logged; compare the
  return value if you want to know.
- `ValueError` for a wrong namespace, limit or key; `TypeError` for settings that are not JSON. In
  settings, `1` and `"1"` differ, but as **names** of a nested mapping JSON writes them alike.
- "Oldest" means written first, not used last. The time stamp of the file counts.
- On Windows a file that is being read cannot be replaced or deleted. The write returns `False`,
  and the entry, which has the same content, stays.
- The checksum protects against damage, not against somebody who can write to the folder. Do not
  put the folder where strangers can write.
- Two processes that miss at the same time both compute. All methods block; from a coroutine use
  `asyncio.to_thread`. Thread-safe.

## Tests

`tests/caching/content_store` covers every length of a truncated file, changed bytes, links,
failing writes, a crash between writing and renaming, many writers of one key, separate budgets,
the order of pruning, orphaned files and keys that must differ.
