# Soak runner

`measurement.soak_runner`

## Problem

A test runs for eight hours, a step fails in the seventh, and the script that wanted to write its
results at the end has written nothing. Or somebody stops it by hand, and the hours are lost.

## When to use it

- Runs of minutes to days that watch memory, handles or latencies under load.
- Load has to alternate with rest, so that the level at rest can be compared.
- The run should end by itself when a limit is passed, and be continued after an interruption.

## Approach

Write every sample as one line, at once. Then the file is the result at any moment: it can be read
while the run goes on, after a crash, and by the run that continues it.

## Baseline implementation

[baseline.py](baseline.py) repeats a step, collects samples in a list and writes the list at the
end.

## Optimized implementation

[optimized.py](optimized.py):

1. A `SoakPhase` has a name, a length and a step to repeat. Without a step it rests.
2. Between two steps, if a sample is due, the figures are read, written as a line of JSON and
   flushed. The next one is due on the same grid, so delays do not add up.
3. Every sample goes to the stop rules. The first reason they give ends the run.
4. The last line says how it ended: `completed`, `stopped` or `failed`, with the reason.
5. `read_soak` reads any such file. A half line at its end, left by a crash, is ignored; without a
   last word the outcome is `unfinished`.
6. `resume=True` goes on at the time where the file ends.

## Usage

```python
import tempfile
import time
from pathlib import Path

from velopt.measurement import SoakPhase, process_memory, run_soak

cache = {}


def step():
    cache[len(cache)] = bytes(1_000)
    time.sleep(0.001)


def sample():
    return {"entries": len(cache), "peak": process_memory().peak_rss}


def too_many(values):
    return "too many entries" if values["entries"] > 100_000 else None


with tempfile.TemporaryDirectory() as folder:
    summary = run_soak(
        [SoakPhase("load", 0.1, step), SoakPhase("rest", 0.1)],
        sample,
        Path(folder) / "soak.jsonl",
        every=0.02,
        stop_rules=[too_many],
    )
print(summary.outcome, summary.steps, "steps,", len(summary.samples), "samples")
print("at rest:", summary.series("entries", phase="rest")[-1])
```

`summary.series(...)` is what `assess_growth` takes. The example of this technique accepts
`--minutes`.

## Benchmark

```bash
velopt bench measurement.soak_runner --quick
```

A simulated load runs once to its end and once into a failure at nine tenths. Both variants must
give the same samples for the good run; `kept_after_break` counts what can be read after the other.

## Time complexity

O(steps + samples). Each sample costs one small write.

## Space complexity

O(1) while running. The summary at the end reads all samples into memory.

## Trade-offs

- Steps run one after another in the calling thread. For parallel load, let a step start and join a
  batch, or use `measurement.open_loop`.
- A step repeats as fast as it can. If you want a rate, let it sleep.
- For runs of seconds a list is enough.
- A step that keeps load threads of its own must count those that die and replace them.
  Otherwise the long run silently becomes quieter.

## Limitations

- A flushed line survives the end of the process. After a power cut the last lines may be missing,
  because the file is not forced to the disk.
- A step that hangs also stops the samples. Give it a timeout of its own.
- Phases follow the clock. A step that lasts longer than the whole next phase skips it, and that
  phase then has no samples: `series(name, phase=...)` is empty. Make phases much longer than steps.
- Time does not include pauses between a break and its continuation; state in memory is not
  restored.
- An existing file raises `FileExistsError` unless `resume` is set. A damaged line in the middle of
  a file raises `ValueError` when reading.
- `ValueError` for no phases, a phase without length, or a sampling interval that is not positive.

## Tests

`tests/measurement/soak_runner` uses a clock of its own: order and length of phases, the grid of the
samples, stop rules, failure of a step and of the sampler, an interruption, reading during the run,
half lines, continuation, and that nothing is overwritten.
