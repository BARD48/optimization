# Direct counters

`measurement.direct_counters`

## Problem

A monitor wants the processor time and memory of every group, worker or device, every few seconds.
It asks a management interface, or starts a command line tool, once for each object. Each answer is
a complete document of which two numbers are used. With a few hundred objects, the monitor itself is
among the busiest programs on the machine.

## When to use it

- The counters exist as small text files, one folder for each object, as in the control group and
  device folders of Linux, or as written by your own services.
- There are many objects, or samples are taken often.
- Only a few counters of each object are needed.

## Approach

List the folder of objects once, and open only the wanted files. Treat everything that is not a
complete number as unknown. Report what the sample itself has cost.

## Baseline implementation

[baseline.py](baseline.py) asks for one object after the other: `by_query` through an interface in
the same process that answers with a JSON document, `by_process` through a child process that runs
[tool.py](tool.py).

## Optimized implementation

[optimized.py](optimized.py):

1. Lists the folders below `root` with one `scandir`.
2. Opens each wanted file, reads it with a single `read` and closes it.
3. Accepts one whole number, or lines of a key and a whole number, and only if the last line is
   complete. Whatever else it finds makes this file unknown in this sample.
4. Leaves out an object whose folder has vanished meanwhile.
5. `counter_rates(before, after)` gives the growth in a second, and `None` for a counter that is
   new, unknown or smaller than before.

## Usage

```python
import tempfile
from pathlib import Path

from velopt.measurement import CounterFiles, counter_rates

with tempfile.TemporaryDirectory() as root:
    group = Path(root, "worker-1")
    group.mkdir()
    (group / "cpu.stat").write_text("usage_usec 1000\nuser_usec 800\n")
    (group / "memory.current").write_text("4096\n")
    reader = CounterFiles(root, ["cpu.stat", "memory.current"])
    before = reader.sample()
    (group / "cpu.stat").write_text("usage_usec 51000\nuser_usec 40800\n")
    after = reader.sample()

print(after.objects["worker-1"], after.unknown)
print(counter_rates(before, after)["worker-1"]["cpu.stat:usage_usec"] > 0)
print(after.files, "files,", after.seconds < 5)
```

| Field of a sample | Meaning |
|---|---|
| `objects` | object → counter → value; a counter is `file` or `file:key` |
| `unknown` | pairs of object and file that could not be read this time |
| `at` | the time on `clock` when the sample began |
| `files`, `seconds` | what the sample has cost |

## Benchmark

```bash
velopt bench measurement.direct_counters --quick
```

Folders with four counter files each are made in a temporary place, some of them half-written. Two
of the files are wanted. Both ways must give the same counters and the same unknowns. The question
for each object stays inside of the process. A real tool or daemon costs more than that; the
example shows a child process for comparison.

## Time complexity

O(n × f) for n objects and f wanted files. The baseline reads all files of each object and writes
and parses a document in addition.

## Space complexity

O(n × f) for the sample, and one file of at most 64 KiB while reading.

## Trade-offs

- For a handful of objects once a minute, the tool that everybody knows is the better choice.
- You depend on the names and the format of the files. An interface may hide changes in them.
- An interface can offer facts that no file has, such as readable names of the objects.

## Limitations

- **Unknown is not zero.** Check `unknown`, and expect `None` from `counter_rates`.
- The files are read one after another, so the counters of a sample are not of exactly one moment.
- An object that was removed and created again under the same name is noticed only if its counters
  are smaller than before.
- Negative numbers, fractions, several numbers in a line and files above 64 KiB are unknown.
- `counter_rates` is for counters that only grow, not for a level such as memory in use.
- `OSError` if `root` cannot be listed. `ValueError` for an empty list of files, or for two samples
  that are not in order.
- Synchronous, with short reads. Safe for threads. In asyncio code, call it with `to_thread` if
  `root` lies on a slow disk.

## Tests

`tests/measurement/direct_counters` compares random folders with the interface, and covers objects
that come, go and vanish during a sample, resets, half-written, unreadable and strange files, links,
the cost figures and open files.
