# Remembering what was refused

`reliability.remember_refused`

## Problem

Among the items of a regular run are some that can never be taken: too large, of an unsupported
type, protected. The run finds that out after it has fetched them, forgets it, and fetches them
again the next time. Such items often cost more than all the others together.

## When to use it

- The same collection is visited again and again.
- Finding out that an item is refused is expensive.
- Items have a version, such as an ETag, a hash, or size and time of change.

## Approach

Keep a refusal together with the version of the item and with the policy that refused it. Skip the
item while both are the same. Never keep a failure that may pass by itself.

## Baseline implementation

[baseline.py](baseline.py) tries every item in every run.

## Optimized implementation

[optimized.py](optimized.py), class `RefusalMemory`:

- `attempt(item, version, work)` calls `work` unless this version is known to be refused. If `work`
  raises `Refused`, that is remembered. Every other error passes through and is not.
- `reason(item, version)` and `remember(item, version, reason)` do the same in two steps.
- The policy is stored in the file. With another one, all refusals are void and everything is tried
  again.
- The file is written completely under another name and then takes the place of the old one. If it
  is missing or damaged, the memory starts empty.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.reliability import RefusalMemory, Refused


def fetch():
    print("fetching")
    raise Refused("larger than 10 MB")


with tempfile.TemporaryDirectory() as folder:
    for run in range(3):
        with RefusalMemory(Path(folder) / "refused.json", {"max_mb": 10}) as memory:
            try:
                memory.attempt("video.mp4", version="etag-1", work=fetch)
            except Refused as refusal:
                print("run", run, refusal.reason, "- known:", refusal.remembered)
```

Run the example with `velopt demo reliability.remember_refused`.

## Benchmark

```bash
velopt bench reliability.remember_refused --quick
```

Five runs over the same documents, one in ten too large. The accepted documents must be the same.
Reported are the number of fetches and their bytes.

## Time complexity

O(1) for a look-up. Loading and saving are O(number of refusals).

## Space complexity

O(number of refusals), at most `max_items`. Above that, those unused for the longest time go first
and are found anew.

## Trade-offs

- An item whose version does not change when its content does would be skipped for ever. Choose the
  version with care.
- Everything a refusal depends on must be in the policy. If you forget to add the version of a
  parser, items stay refused after it learned to read them.
- When refusing is cheap, for instance from a size in the listing, check that first and save the
  memory.

## Limitations

- Raise `Refused` only for what is final. A server that is overloaded has not refused.
- Refusals since the last `save` are lost in a crash and are found anew.
- Processes that share one file overwrite each other's additions. Nothing breaks, but use a table in
  a database if many of them run at once.
- Thread-safe. Two threads that try the same unknown item at the same time both do the work. `save`
  writes to disk: from async code, call it in a thread.
- `OSError` from `save` when the file cannot be written; the old file is then untouched.

## Tests

`tests/reliability/remember_refused` covers new versions, changed policies, temporary failures, the
bound and its order, damaged files of many kinds, a failing disk, and threads that save while others
add.
