# Layer order

`io.layer_order`

## Problem

An image recipe copies the project and then installs its dependencies. A builder caches the result
of each step, but only up to the first one whose input has changed. So every commit, however
small, installs all dependencies again, and every machine that uses the image downloads that large
layer again.

## When to use it

- Images are built often, and the dependencies change much less often than the sources.
- The recipe carries a revision, a date or a build number.
- You want to find such a recipe in a check, or see what another order would save, without a
  builder.

## Approach

Order the steps by how often their input changes: the base, the list of dependencies, their
installation, the sources, and last the values that are new in every build.

## Baseline implementation

[baseline.py](baseline.py) writes the recipe in the order in which one thinks of it: the values,
one copy of everything, the installation.

## Optimized implementation

[optimized.py](optimized.py) has two tools for a small, documented part of the Dockerfile format:

1. `check_layers(recipe)` warns about a `COPY` of more than the manifests before an installation,
   and about values that are new in every build and set before a step that does not use them.
2. `simulate_builds(recipe, files, changes)` works through a list of changes with a cache like that
   of a builder. The key of a step is made from the key of the step before it, its text, the
   versions of the files it copies, and for `RUN` the build arguments known at that point. A step
   with a new key is done again, and its size is counted.

The supported lines are `FROM`, `ARG`, `ENV`, `WORKDIR`, `COPY` of files and folders, `RUN`, and
those that only describe the image, such as `CMD`. Anything else raises `RecipeError`.

## Usage

```python
from velopt.io import SourceChange, check_layers, simulate_builds

recipe = """
FROM python:3
WORKDIR /app
COPY . .
RUN pip install -r requirements.txt
CMD python main.py
"""
for warning in check_layers(recipe):
    print("line", warning.line, warning.reason)

better = recipe.replace("COPY . .\n", "COPY requirements.txt ./\n").replace("CMD", "COPY . .\nCMD")
print(check_layers(better))

files = {"requirements.txt": 100, "main.py": 500}
commit = SourceChange(files={"main.py": 520})
size = {"pip install -r requirements.txt": 90_000_000}
for order in (recipe, better):
    first, second = simulate_builds(order, files, [commit], run_bytes=size)
    print("after the commit:", len(second.rebuilt), "steps,", second.shipped_bytes, "bytes")
```

| Name | Meaning |
|---|---|
| `per_build` | names of arguments and variables that are new in every build |
| `manifests`, `installs` | which files list dependencies, and which commands install them |
| `SourceChange(files, args)` | new sizes of files (`None`: deleted) and new build arguments |
| `build.rebuilt`, `build.shipped_bytes` | lines that were done again, and the size of their layers |
| `build.content` | what the image holds at the end |

## Benchmark

```bash
velopt bench io.layer_order --quick
```

The same steps in two orders are simulated for a history of commits. After every commit both
images must hold the same files in the same versions. `rebuilt_steps` and `shipped_mb` are the
result; the time is that of the simulation only.

## Time complexity

O(b × (s + f)) for b builds, s steps and f files. The check is O(s²) for s steps.

## Space complexity

O(b × (s + f)), because the content of every simulated image is kept.

## Trade-offs

- The better order has one more `COPY`, and a list of manifests that must be kept complete.
- If the installation needs the sources, for example to build the project itself, split it: the
  dependencies first, then the project with `pip install --no-deps .`.
- When dependencies change with nearly every commit, the order makes no difference.
- Builders have further means, such as caches that are kept between builds. They help when the
  installation does have to run.

## Limitations

- One stage, no options of `COPY`, no wildcards, no quoted names. `RecipeError` names the line.
- The simulation knows sizes and versions, not contents. A file that changes back to an earlier
  content counts as new, and a command is assumed to give the same result every time.
- Files that an ignore file keeps out must not be in `files`; see `io.build_context`.
- `RecipeError` also for a `COPY` that finds nothing, and for arguments or commands that are not
  in the recipe.
- `installs` is a list of well-known commands. A script that installs something is not noticed.
- Pure functions without state; safe for threads.

## Tests

`tests/io/layer_order` covers the format with its errors, warnings for good and bad orders, which
change rebuilds which lines, arguments and variables, targets of `COPY`, returns to earlier
arguments, and random histories in which all orders must give the same image.
