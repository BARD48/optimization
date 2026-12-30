# Import cost

`measurement.import_cost`

## Problem

A command takes a second to start, a pool of workers needs gigabytes before the first job, and
nobody knows which import is behind it. A timer around the import in the running program shows
nothing, because the module, or most of what it pulls in, is loaded already.

## When to use it

- Start-up time or the base memory of each worker matters: commands, functions on demand, pools.
- You decide whether to import a heavy library at the top of a file or inside a function.
- A test should fail when a package begins to pull in something large.

## Approach

Start a new interpreter, import exactly one module, and read the clock, the number of loaded
modules and the peak memory in there. Do the same without an import, and subtract.

## Baseline implementation

[baseline.py](baseline.py) times the import in the running program.

## Optimized implementation

[optimized.py](optimized.py):

1. Starts the same interpreter with a small script, and passes the module name as an argument, never
   as code.
2. The child reads the clock around the import, then counts `sys.modules`, then asks the system for
   its peak memory.
3. An empty child runs next to each real one. Its peak is taken off.
4. The medians over `runs` pairs are returned.
5. If the import raises, exits or hangs, the last line of the error is returned in `error`.

## Usage

```python
from velopt.measurement import import_cost

cost = import_cost("decimal", runs=1)
print(cost.seconds, "s,", cost.modules, "modules, peak +", cost.peak_bytes, "bytes")
print(import_cost("no_such_module", runs=1).error)
```

To see which of the modules inside is slow, run `python -X importtime -c "import name"`.

## Benchmark

```bash
velopt bench measurement.import_cost --quick
```

Both variants must agree about which modules can be imported. `modules_counted` is how many modules
each way sees being loaded. The run time is that of starting interpreters, by design.

## Time complexity

2 × `runs` interpreter starts, plus `runs` imports.

## Space complexity

O(1) in this process; each child has the memory of the import for a moment.

## Trade-offs

- It is slow, and meant for a test or a decision, not for a running service.
- Moving an import into a function shifts its cost to the first call. It does not remove it.
- Two modules that share a dependency each show its full price. Together they cost less.

## Limitations

- The very first import of new code also compiles it, and reads it from the disk. The median of
  three runs hides that; use a machine that was just started if that is your question.
- Importing runs the module's code, with all of its effects. Do not measure modules you do not
  trust.
- The child sees the environment and the current folder of this process, not changes to `sys.path`.
  Only `PYTHON_COLORS` is set to `0`, so that `error` is plain text.
- The peak includes memory that was given back, and is `None` where the system reports none. Small
  differences are within the noise of the system.
- `ValueError` for something that is not a module name. Failing imports are never raised. A child
  that hangs is ended at `timeout`; processes that it started may stay.

## Tests

`tests/measurement/import_cost` imports small modules written for the purpose: one that takes
memory, one that prints, and ones that raise, exit and hang. It also checks that what this process
has loaded does not matter, and that code cannot be smuggled in as a name.
