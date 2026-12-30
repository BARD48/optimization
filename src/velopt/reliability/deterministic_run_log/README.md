# A log for running answers

`reliability.deterministic_run_log`

## Problem

An answer takes a minute and is streamed as it is made. The reader's connection breaks after fifty
seconds: a lift, a new network, a closed laptop. The answer is gone, or it is made again from the
start, at full cost and perhaps with another text.

## When to use it

- Making an answer is slow or expensive: generated text, long reports, builds, exports.
- Readers may come back, or several of them follow the same run.

## Approach

Separate the two sides. The producer appends to a log and does not care who reads. A reader asks for
the text from a position on, and comes back with the position it has reached. The log is bounded, and
runs expire. A sign of life from the producer tells a run that is still going on from one whose
process has died.

## Baseline implementation

[baseline.py](baseline.py) streams straight to the reader. After a loss, the answer is made again.

## Optimized implementation

[optimized.py](optimized.py) keeps runs in an SQLite file.

- `log.start(run)` returns a `RunWriter`. It collects small pieces and stores them together, by size
  or age. `beat()` is the sign of life while nothing is written. As a context manager it marks the
  run as `finished`, or as `failed` after an exception.
- `log.read(run, position)` returns a `RunPart` with `text`, the next `position` and the `state`:
  `running`, `finished`, `failed` or `lost`.
- `log.follow(run, position)` yields parts until the run has ended.

The position counts characters, so it does not depend on how the text was cut into pieces.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.reliability import ResumableLog

with tempfile.TemporaryDirectory() as folder, ResumableLog(Path(folder) / "runs.db") as log:
    with log.start("run-1", piece_chars=10) as writer:
        for word in ("one ", "two ", "three ", "four "):
            writer.write(word)
        part = log.read("run-1")  # a reader, while the run is going on
        print(repr(part.text), part.position, part.state)
    # The connection was lost. The reader comes back with its position.
    for part in log.follow("run-1", part.position):
        print(repr(part.text), part.position, part.state)
```

Run the example with `velopt demo reliability.deterministic_run_log`.

## Benchmark

```bash
velopt bench reliability.deterministic_run_log --quick
```

A reader loses its connection three times. The text it has at the end must be the same each time.
Reported are the pieces that had to be produced and the writes to the log. The second variant stores
every piece by itself, to show what collecting them saves.

## Time complexity

O(length) for producer and reader. A part is found through an index.

## Space complexity

At most `max_chars` for each run that is younger than `keep_seconds`, on disk.

## Trade-offs

- The reader sees text later, by the time that pieces are collected and by the distance between two
  polls. Smaller values cost more writes and more reads.
- If answers are cheap and short, making them again is simpler.
- A run goes on although nobody reads it. If that is waste, cancel it on purpose.

## Limitations

- SQLite serves the processes of one machine. For several machines, the same two tables work in a
  database server, or use a stream store with positions.
- `lost` means "no sign of life for `lost_after` seconds". It can be wrong for a producer that is
  only slow; when it writes again, the run is `running` again. Lost runs are never `finished`.
- Clocks are compared between processes, so they must agree to within a few seconds.
- The writer never raises for a log that fails; look at `writer.broken`. It keeps up to `max_chars`
  and tries again now and then. If the log does not come back, readers find the run `lost`.
- `PositionGone` when the text at a position was dropped, `UnknownRun` when a run never was or has
  expired, `ValueError` for a position that was not reached or a run id that is in use.
- Text with lone surrogates cannot be stored; the log is given up then.
- `ResumableLog` is thread-safe, a `RunWriter` belongs to one thread. Calls block for a moment: from
  async code, use a thread.

## Tests

`tests/reliability/deterministic_run_log` resumes at every position for random pieces, follows with
several readers and with a second connection, and covers the bound, expiry, dead producers, collected
pieces, and logs that fail for a while or for ever.
