# Syncing changes only

`reliability.delta_sync`

## Problem

A copy of a collection is refreshed by listing all of it, although almost nothing has changed.
Asking for changes since the last run is cheaper, but easily wrong: if the position is saved too
early, or taken from the end of the run, changes are missed for ever and nobody notices.

## When to use it

- The source can tell its changes since a position, deletions included: a change token, a sequence
  number, a log table.
- The copy must end up equal to the source, even if a run is interrupted.

## Approach

Read the source's position first, then the changes since the old position, then save the new one.
What changes meanwhile is after the new position and is read again. If the old position is missing,
expired or from another source, list everything.

## Baseline implementation

[baseline.py](baseline.py) lists all items in every run and removes the others from the copy.

## Optimized implementation

[optimized.py](optimized.py), function `sync_changes(source, copy, checkpoint, save)`. The source is
an object with four methods:

| Method | Returns |
|---|---|
| `identity()` | a name for this collection and its history |
| `position()` | the present end of the history |
| `changes(since)` | `Change` objects, oldest first; raises `CheckpointExpired` when it cannot tell |
| `list_all()` | pairs of id and value |

`save` gets a `SyncCheckpoint` after everything was applied. Items are removed after a full listing
only when that listing has ended.

## Usage

```python
from velopt.reliability import Change, sync_changes


class Source:
    def __init__(self):
        self.items, self.log = {"a": 1, "b": 2}, []

    def identity(self):
        return "source 1"

    def position(self):
        return str(len(self.log))

    def list_all(self):
        return list(self.items.items())

    def changes(self, since):
        return self.log[int(since) :]


source, copy, saved = Source(), {}, []
print(sync_changes(source, copy, None, saved.append))

source.items = {"a": 5}
source.log += [Change("a", 5), Change("b", deleted=True)]
print(sync_changes(source, copy, saved[-1], saved.append))
print(copy == source.items)
```

Run the example with `velopt demo reliability.delta_sync`.

## Benchmark

```bash
velopt bench reliability.delta_sync --quick
```

Ten runs with some changes, additions and deletions between them. The copies must be equal after
every single run. Reported is the number of rows that were read from the source.

## Time complexity

O(number of changes) for a run, O(number of items) when everything is listed.

## Space complexity

O(1) besides the copy; O(number of items) for the ids during a full listing.

## Trade-offs

- When most items change between two runs, a full listing is as cheap and simpler.
- A source that forgets to report a change makes the copy wrong until the next full listing. If you
  do not trust it completely, pass `None` as the checkpoint once a week.
- Changes made during a run are read twice.

## Limitations

- During a run, and after one that broke off, the copy is between two states, and an item may show
  an older value for a moment. It is equal to the source again after the next complete run.
- `identity()` must change when the history starts anew, for instance after a restore from a backup.
  Otherwise an old position may point into the wrong history.
- A full listing that comes back empty by mistake empties the copy. See
  `reliability.mass_change_guard`.
- Errors of the source, the copy and `save` reach the caller; the checkpoint is then not saved.
- One run at a time for each copy. For an async source, collect a page at a time outside.

## Tests

`tests/reliability/delta_sync` runs random histories with deletions, interruptions at any point,
changes during a run and a history that is cut, and compares the copy with the source and with a
full listing.
