# Lazy import

`memory.lazy_import`

## Problem

`import` at the top of a file loads a library in every process that loads the file: each worker,
each command-line call, each test run. A library that only one rare function needs costs start-up
time and memory in all of them.

## When to use it

- A large library is used by few functions, or only by some of the processes.
- An optional dependency: the rest of the program has to work without it.
- Importing inside each function that needs it would repeat the same line in many places.

## Approach

Put a small stand-in where the module would be. The first attribute asked of it imports the module.

## Baseline implementation

[baseline.py](baseline.py) imports the module at once, as the statement does.

## Optimized implementation

[optimized.py](optimized.py):

1. `lazy_import(name)` returns a `LazyModule` and imports nothing.
2. The first attribute access imports the module. Python's own import lock makes that happen once,
   whichever thread comes first.
3. A missing module raises `MissingModule` with its name and your `hint`. If the module is there but
   something it needs is not, the original error passes through.
4. `require()` answers "is it installed?" at the start of a program by looking for the file. Neither
   the module nor its parent package runs.

## Usage

```python
from velopt.memory import lazy_import

statistics = lazy_import("statistics")
charts = lazy_import("matplotlib.pyplot", hint="pip install matplotlib")

statistics.require()  # installed? raises MissingModule if not, imports nothing
print(statistics.mean([1, 2, 6]))  # imported here
```

For type checkers, import the real module under `if TYPE_CHECKING:` and create the stand-in in the
`else` branch.

Run the example with `velopt demo memory.lazy_import`.

## Benchmark

```bash
velopt bench memory.lazy_import --quick
```

A generated program names several generated libraries and needs one. The answers are compared, and
`libraries_loaded` counts how many were really loaded.

## Time complexity

Creating a stand-in is O(1). The first use costs the import; each later attribute access one extra
Python call.

## Space complexity

One small object for each module that is not used.

## Trade-offs

- **The cost moves to the first use.** In a server that is the first request. Load what every request
  needs at the start.
- An error in the module appears at the first use too. Call `require()` at the start, and have a test
  that really imports it.
- In a hot loop, fetch the function once: `mean = statistics.mean`.
- An import inside the one function that needs it does the same without any helper. Newer Python
  versions are also getting a `lazy import` statement; prefer it once you can require it.

## Limitations

- Only attribute access is forwarded. `from module import name` has to be written as
  `module.name`, and attributes cannot be set through the stand-in.
- A module attribute called `require` is hidden by the method of that name.
- `MissingModule` is a `ModuleNotFoundError`, so `except ImportError` catches it. It is raised by
  attribute access, also inside `hasattr`.
- `require()` finds modules on `sys.path`. It does not ask special import hooks about submodules.
- Safe between threads. If two threads import modules that import each other, Python's usual rules
  for circular imports apply.

## Tests

`tests/memory/lazy_import` starts a fresh process to prove that nothing is loaded before its use,
and covers `require` on packages, missing modules, missing dependencies and threads.
