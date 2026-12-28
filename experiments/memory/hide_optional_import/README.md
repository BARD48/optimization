# Hide an optional import

`memory.hide_optional_import`

An experiment: safe to run, but not recommended as a rule. See Trade-offs.

## Problem

A library supports a heavy package and loads it whenever it is installed, needed or not. Your process
pays for it with time at the start and with memory for as long as it lives.

## When to use it

- The package has to stay installed, because another process or another part needs it.
- The library imports it inside `try: ... except ImportError` and works without it.
- The library has no setting to leave it out. You have looked.

## Approach

Python looks into `sys.modules` before it searches for a module. An entry of `None` there means "do
not import this", and the import fails as if the package were missing. Put that entry there while the
library is imported, and take it away again.

## Baseline implementation

[baseline.py](baseline.py) imports the library, which loads what it finds.

## Optimized implementation

[optimized.py](optimized.py), `hidden_imports(*names)`, a context manager:

1. Refuses packages that are loaded already.
2. Hides the names, and brings them back after the block, also after an error. Blocks may be nested or
   overlap; a name comes back when the last block that hides it ends.
3. If the missing package leaves the block as an error, it was not optional. That is reported as
   `NotOptional`, with the original error as its cause.

## Usage

```python
import sys
from pathlib import Path

from experiments.memory.hide_optional_import import hidden_imports

Path("demo_heavy.py").write_text("print('loading a lot')")  # two small stand-ins
Path("demo_library.py").write_text(
    "try:\n    import demo_heavy\nexcept ImportError:\n    demo_heavy = None\n"
)
sys.path.insert(0, ".")

with hidden_imports("demo_heavy"):
    import demo_library

print(demo_library.demo_heavy)
sys.path.remove(".")
```

Experiments are not part of the installed package; run this from a checkout.

## Benchmark

```bash
velopt bench memory.hide_optional_import --quick
```

A made-up library is imported with and without a made-up package of several modules, and used. Its
results must be equal. `modules_loaded` counts the modules of both.

## Time complexity

O(number of names). What is saved is the time to load the package and everything below it.

## Space complexity

O(number of names). What is saved is what the package keeps in memory.

## Trade-offs

Why it is not recommended:

- **It is fragile.** It depends on how the library guards its import. After an update it may catch
  another error, look for the package in another way, or need it.
- The library then runs on a path that its authors test less, and may be slower or give slightly
  different results there. Nothing in the program shows why.
- An environment without the package, a lazy import (`memory.lazy_import`) or a setting of the library
  does the same in the open.
- If any other part of the process uses the package, it is loaded anyway and nothing is saved.

## Limitations

- **It holds for the whole process.** While the block runs, an import of the package in another thread
  fails too. Use it at the start, before there are threads, and keep only the one import in the block.
- The library keeps its decision until the process ends. If it imports the package later, inside a
  function, it finds it again.
- When `NotOptional` is raised, modules that the library had loaded before the failure stay loaded.
- Top-level names only; everything below is hidden with them. `ValueError` for other names,
  `AlreadyLoaded` for packages that are there already.
- In async code there must be no `await` in the block.

## Tests

`tests/experiments/memory/hide_optional_import` uses small packages in a temporary folder and covers
guarded and unguarded imports, `find_spec`, errors, loaded packages, nested blocks and threads.
