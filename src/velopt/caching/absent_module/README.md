# Missing optional module, searched once

`caching.absent_module`

## Problem

A function uses an optional module if it is installed: `try: import fast_lib`, `except
ImportError:` do without. When the module is there, Python finds it in `sys.modules` after the
first import. When it is missing, nothing is remembered, so each call walks through all folders of
`sys.path` again.

## When to use it

- An optional import stands inside a function that is called often, in your code or in a library.
- The module is missing in this installation, and nobody installs it while the process runs.

## Approach

Check once whether the module exists. If not, record its absence in the place where the import
system looks first.

## Baseline implementation

[baseline.py](baseline.py) imports each time. Python searches again after each failure.

## Optimized implementation

[optimized.py](optimized.py):

1. `importlib.util.find_spec` tells whether the module exists, without running it. For `a.b`, the
   package `a` is imported, as in `import a.b`.
2. If it does not exist, `sys.modules[name]` is set to `None`. This is documented behaviour:
   importing such a name raises `ModuleNotFoundError` at once. The missing parent is recorded as
   well.
3. A module that exists is not touched. One that exists but fails to import is not absent; its own
   error stays visible.
4. `remember_absent` returns a function that takes the records back.

## Usage

```python
from velopt.caching import optional_import, remember_absent


def dumps(value):
    try:
        library = optional_import("a_faster_json_library")
    except ImportError:
        import json as library
    return library.dumps(value)


assert dumps([1, 2]) == "[1, 2]"

# For imports in code that is not yours, once at the start of the process:
undo = remember_absent("another_optional_library", "json")
undo()  # before installing something at run time, or at the end of a test
```

## Benchmark

```bash
velopt bench caching.absent_module --quick
```

A missing module is asked for many times. Both variants must raise the same type of exception for
the same name; the time is compared. It depends on how many entries `sys.path` has and on the file
system.

## Time complexity

O(1) per call. A search costs O(entries of `sys.path` × names tried in each).

## Space complexity

One dictionary entry per missing name.

## Trade-offs

- An import at the top of the file, with a flag for "not there", is the simplest solution where
  you can write it so. This technique is for imports that must stay inside functions, and for
  libraries.
- A module that is installed is found quickly anyway; there is nothing to gain.
- A few calls per second do not matter. The search is slow only compared with a function that does
  very little.

## Limitations

- The record holds for the whole process. A module that is installed later is not found until
  `undo()` is called (`importlib.invalidate_caches()` may be needed as well).
- Code that looks into `sys.modules` and does not expect `None` there can be surprised.
- `importlib.util.find_spec(name)` returns `None` for a recorded name, as for a missing one.
- The text of the exception differs from that of a normal search; its type and its `name` are the
  same.
- An empty or relative name is a `ValueError` in `remember_absent`.
- Thread-safe.

## Tests

`tests/caching/absent_module` counts the searches of the import system with a finder of its own,
and covers real and broken modules, names inside packages, missing parents, undo, repeated records
and modules that appear later.
