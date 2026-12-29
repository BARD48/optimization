# A dump that needs no turn of the interpreter

`measurement.native_hang_dump`

## Problem

A service stands still and a watcher thread is there to say where. But a regular expression that
backtracks, arithmetic on huge integers or a native library can keep the interpreter's global lock.
The watcher cannot run either, and looks when it is all over.

## When to use it

- An `asyncio` service hangs now and then, and a watcher or sampler in Python shows nothing.
- You suspect compiled code that does not release the lock.
- You want the stacks of all threads at the moment of the hang, also if it never ends.

## Approach

`faulthandler.dump_traceback_later` waits in a native thread and writes all stacks without the
lock. Let the event loop arm it again and again. A loop that runs never lets it fire.

## Baseline implementation

[baseline.py](baseline.py) is a Python thread that reads the loop's stack when the loop is late.

## Optimized implementation

[optimized.py](optimized.py), the class `HangDump`:

1. Takes the ownership of the process's one dump timer, and refuses a second owner.
2. Measures what arming costs and chooses how often to do it, unless you say.
3. On each sign of life: cancels the timer, notes whether the file grew, records the gap if it was
   long, with the processor time of the loop's thread and of the process, and arms again.
4. Stops arming at `max_dumps` dumps or `max_bytes` bytes.
5. `stop` cancels the timer before it closes the file.

## Usage

```python
import asyncio
import os
import re
import tempfile

from velopt.measurement import HangDump


def check(text):
    return re.match(r"(a+)+$", text)  # backtracks, and keeps the lock


async def main(path):
    async with HangDump(path, timeout=0.05, interval=0.01) as dump:
        await asyncio.sleep(0.02)
        check("a" * 21 + "b")
        await asyncio.sleep(0.02)
    for gap in dump.gaps():
        print(f"away {gap.seconds:.2f} s, {gap.kind}, dumped: {gap.dumped}")


with tempfile.TemporaryDirectory() as folder:
    asyncio.run(main(os.path.join(folder, "hang.txt")))
```

| Name | Meaning |
|---|---|
| `timeout` | a stall longer than this is dumped while it lasts; default 1 s |
| `interval`, `budget` | how often to arm again; by default chosen from the cost, which stays below `budget` |
| `max_dumps`, `max_bytes` | when to stop writing |
| `gap.kind` | `computed` here, `kept out` by another thread, `waited`, or `mixed` |

## Benchmark

```bash
velopt bench measurement.native_hang_dump --quick
```

A stall that sleeps and two that keep the lock. `named_while_hanging` is 1 when the culprit was
seen while the stall still lasted. Where the lock is free, the watcher thread does as well and the
native timer brings nothing.

## Time complexity

For each sign of life one cancel and one start of a native thread, and a look at the file's size.

## Space complexity

O(`max_gaps`) records in memory, at most `max_bytes` and one dump in the file.

## Trade-offs

- Arming starts a new thread each time. Where that is slow, the chosen interval is long, and stalls
  between `timeout - interval` and `timeout` are dumped only sometimes.
- One stall gives one dump, of one moment. A sampler gives weights; see
  `measurement.stall_sampler`, which also names the line when the lock is free.
- The dump is text for people. It names functions and lines, not values.

## Limitations

- **The timer belongs to the whole process.** Another library or test runner that uses
  `dump_traceback_later` silently replaces it, and is silently replaced by it. The class can refuse
  only a second object of its own. What another user had armed cannot be read or restored.
- The stacks are read without the lock. CPython says that they may then be incomplete; under a
  Python without a global lock the reading is less safe.
- The processor clocks can be coarse (on Windows about 16 ms), so `kind` means little for short
  gaps. A process that got no processor looks like one that waited.
- A process that is frozen or killed writes nothing.
- Needs a path to a file of its own: other writers would be taken for dumps.
- `RuntimeError` without a running loop or if the timer has an owner; `OSError` if the file cannot
  be opened; `ValueError` for impossible options. Start and stop belong to the loop's thread. Stop
  before the loop ends, or the timer fires once more.

## Tests

`tests/measurement/native_hang_dump` runs a regular expression that keeps the lock in a child
process: the dump has the function on the stack while the Python watcher sees it only at the end.
With a stand-in timer it covers the limits, ownership, cancellation, the kinds of gap, the chosen
interval and wrong options.
