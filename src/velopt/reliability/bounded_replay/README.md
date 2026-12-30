# Bounded replay of a backlog

`reliability.bounded_replay`

## Problem

After a restart, a process loads everything it has missed. After a long pause that is more than its
memory holds. It is killed, starts again with a backlog that has grown in the meantime, and is
killed again. No progress was saved, so nothing gets better by itself.

## When to use it

- A consumer catches up from a log, a queue table or a change feed that has rising positions.
- The backlog can become much larger than usual.
- Applying an entry twice does no harm, or can be made harmless.

## Approach

Read a block of fixed size, apply it, save the position, and only then read the next one. Memory is
bounded by the block. A crash costs one block, not the whole way.

## Baseline implementation

[baseline.py](baseline.py) reads everything after the checkpoint in one go and saves the position at
the end.

## Optimized implementation

[optimized.py](optimized.py):

- `replay(read, apply, checkpoint)` runs the loop. It checks that positions rise and that a block is
  no larger than asked for, because a `read` that breaks this could skip entries or never end.
- `FileCheckpoint` keeps the position in a file. A new file is written completely, flushed to the
  disk, and then takes the place of the old one.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.reliability import FileCheckpoint, replay

log = [(number, f"event {number}") for number in range(1, 2001)]
total = []

with tempfile.TemporaryDirectory() as folder:
    checkpoint = FileCheckpoint(Path(folder) / "position")
    report = replay(
        read=lambda after, limit: log[after : after + limit],
        apply=total.extend,
        checkpoint=checkpoint,
        block_size=500,
    )
    print(report.applied, "entries in", report.blocks, "blocks")
    print("next start begins after", checkpoint.load())
```

With a database, `read` is `... WHERE position > ? ORDER BY position LIMIT ?`. Any object with
`load()` and `save(position)` can be the checkpoint. Run the example with
`velopt demo reliability.bounded_replay`.

## Benchmark

```bash
velopt bench reliability.bounded_replay --quick
```

The same backlog is applied both ways. Checksum over all entries in order, count and last position
must be equal. Reported are the most entries held at once and the number of checkpoints; compare
the memory columns as well.

## Time complexity

O(n) for n entries, plus one read and one checkpoint for each block. A last read finds nothing.

## Space complexity

O(block size). The baseline needs O(n).

## Trade-offs

- More round trips and more checkpoints than one large read. A very small block makes them
  dominate; a large one costs more memory and repeats more after a crash.
- For a backlog that surely fits into memory, one read is simpler.

## Limitations

- **At least once.** The entries of the last block may be applied a second time after a crash. If
  that must not happen, let `apply` save the position in the same transaction as its effects, and
  let `load` read it from there.
- The bound is a number of entries. A few very large entries still need their space.
- An entry that always fails stops the replay at its block each time. Set such entries aside in
  `apply`.
- The replay ends when `read` returns nothing. If writers are faster than `apply`, it does not end.
- `FileCheckpoint` survives a killed process. After a loss of power an older position may come back,
  and more than one block is then repeated; nothing is lost.
- One replay for each checkpoint. It blocks; from async code, run it in a thread.

## Tests

`tests/reliability/bounded_replay` stops the replay before, during and after `apply` and around the
checkpoint of every block, kills a real process, and checks that nothing is missing and at most one
block is repeated. It covers bad logs, damaged checkpoint files and the bound on memory.
