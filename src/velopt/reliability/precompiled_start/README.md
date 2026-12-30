# Precompiled start

`reliability.precompiled_start`

## Problem

Python compiles each source once and keeps the result in `__pycache__`. In a container that is of
little use: the folder is empty in a new image, or cannot be written, or a build tool has changed
the times of the sources, so that the stored files no longer match. Every start of every copy then
compiles the whole program again, just when a restart should be quick.

## When to use it

- A program with many modules is started often in a fresh or read-only environment.
- Images are built with fixed file times, or files are copied without their times.

## Approach

Compile when the image is built, and bind the bytecode to the content of the source and not to its
time (PEP 552). Check at the end of the build that nothing would be compiled at the start.

## Baseline implementation

[baseline.py](baseline.py) calls `compileall`, whose files are compared by time and size.

## Optimized implementation

[optimized.py](optimized.py):

- `compile_tree(folder)` looks at the header of each stored file. If it carries the hash of the
  current source, nothing is done. Otherwise the source is compiled, and the new file replaces the
  old one in one step. Errors are collected and do not end the run.
- `checked=True` makes Python read each source at import and compare its hash. Stale bytecode is
  never run. `checked=False` makes Python trust the file blindly.
- `stale_bytecode(folder)` lists the sources that this interpreter would compile at import, or whose
  bytecode was made from another content, with the reason. A build should end with an empty list.

## Usage

```python
import tempfile
from pathlib import Path
from velopt.reliability import compile_tree, stale_bytecode

with tempfile.TemporaryDirectory() as folder:  # in a build: the folder of your program
    Path(folder, "app.py").write_text("print('hello')\n")
    report = compile_tree(folder)
    print(report.compiled, report.unchanged, report.failed)
    assert not stale_bytecode(folder), "the image would compile at its start"

    Path(folder, "app.py").write_text("print('changed')\n")
    print(list(stale_bytecode(folder).values()))
```

Run it with the interpreter of the image. Run the example with
`velopt demo reliability.precompiled_start`.

## Benchmark

```bash
velopt bench reliability.precompiled_start --quick
```

A package is compiled in each way, then its sources get one fixed time, as in a reproducible build.
What is timed is one start of a new interpreter that imports the package. `compiled_at_start` counts
the sources that were compiled during that start.

## Time complexity

Building: O(bytes of the sources), once. A start reads every bytecode file, and with
`checked=True` every source as well. Nothing is compiled.

## Space complexity

One bytecode file per source, usually of similar size.

## Trade-offs

- For a program with few modules the start of the interpreter itself decides, and there is little
  to win.
- On a developer's machine Python's own way is better: it notices changes and needs no build step.
- `checked=True` reads and hashes every source at each start. Only `checked=False` saves that too.
- The image grows by the bytecode.

## Limitations

- **`checked=False` runs old bytecode without a word if a source changes later**, for instance by a
  patch in the running container. Use it only where files never change after the build.
- Bytecode belongs to one minor version of Python, one implementation and one `-O` level. Run
  `compile_tree` and `stale_bytecode` with the interpreter that will run the program.
- The script given on the command line is always compiled; keep it short and import the rest.
- `PYTHONPYCACHEPREFIX` moves all bytecode to another folder. Set it for both the build and the
  start, or for neither.
- `failed` can name files that are never imported, such as templates with the ending `.py`.
- `OSError` if a folder cannot be listed. Links to folders are not followed.
- Several runs at once on one folder are safe; they only repeat work.

## Tests

`tests/reliability/precompiled_start` starts real interpreters and counts what they compile, changes
sources without changing size or time in both modes, and covers moved trees, other versions, cut-off
files, syntax errors and a folder that cannot be written.
