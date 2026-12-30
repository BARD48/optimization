# Run the tests a change can reach

`measurement.affected_tests`

## Problem

Every change runs the whole test suite, although most tests cannot see it.

## When to use it

- A Python project whose tests take long enough that people wait for them.
- Most modules are used by a small part of the tests.
- A full run still takes place at fixed times and before every release.

## Approach

Read the import statements of all files with `ast`, without importing or running anything. That
gives a graph of who loads whom. Turn it round: from the changed files, walk to everything that can
reach them, and keep the test files. Wherever the text does not settle what is loaded, take more.

**The selection does not replace the full run.** Run all tests at fixed times (for example every
night and on the main branch) and before every release.

## Baseline implementation

[baseline.py](baseline.py) takes every test file.

## Optimized implementation

[optimized.py](optimized.py):

1. Relative imports are resolved from the folder of the file; absolute ones from the source roots
   and from every folder above the file. Where several files fit, all count.
2. `from package import name` counts the package and, if there is one, the module of that name.
   `from package import *` counts every direct module of the package.
3. Loading a file loads every `__init__.py` above it. A test file also depends on every
   `conftest.py` above it, without an import.
4. Imports inside functions, classes, `try` and `TYPE_CHECKING` count like all others.
5. `import_module`, `__import__`, `run_module` and `importorskip` with a constant name are edges,
   and so are `pytest_plugins` and dotted names given to `patch` or `setattr`.
6. A file is **unknown** if it loads computed names, uses `exec`, `eval`, `run_path`, plugin
   discovery or the search path, or cannot be parsed. Tests that reach such a file are selected
   every time.
7. With the graph from `before`, deleted and renamed files keep the edges that led to them.
8. A changed file that is not Python is looked up in your rules. Without a rule, everything runs.
9. Every selected test carries its reason; "everything" says why.

## Usage

```python
from velopt.measurement import SelectionRule, affected_tests, build_import_graph

graph = build_import_graph(
    {"app/__init__.py": "", "app/a.py": "", "tests/test_a.py": "from app import a"}
)
found = affected_tests(["app/a.py"], graph, rules=[SelectionRule("*.md")])
print(found.tests, found.reasons, found.everything, found.why)
```

For a project on disk: `build_import_graph(python_sources(folder))`. Build `before` in the same way
from a copy of the old state, or store `graph.imports` and `graph.unknown` after a run and make an
`ImportGraph` of them again. List the changed paths without rename detection, so that both names
appear. Never start a test runner with an empty list of files: it then runs everything.

## Benchmark

```bash
velopt bench measurement.affected_tests --quick
```

Made-up projects in four layers with a hub that every module imports, one test for each module.
`share_*` is the selected part of the test files for a change at the top, in the middle, at the
bottom, in the hub and in a file that no rule covers. A change to the hub or to an unknown file
selects all: there the reading of the graph is pure cost. The check refuses a selection that lacks
a test which the way the project was made says is needed.

## Time complexity

O(size of the sources) to parse, plus for each import the number of places where it could be found
(source roots and folders above the file). `from package import *` looks at every file once.
O(files + edges) to select.

## Space complexity

O(files + edges), and the contents of the files while the graph is built.

## Trade-offs

- One hub, or an `__init__.py` that imports everything, makes almost every change select almost
  everything. The answer is right; the project is what would have to change.
- One unknown file near the bottom of the graph selects its tests on every change.
- Over-approximation selects tests that could have been left out, for example when two modules
  share a name.
- To choose among jobs from a map that you keep yourself, see `indexing.affected_only`, which also
  counts runs since the last full one. To check that a split run ran all of its tests, see
  `measurement.split_run_check`.

## Limitations

- **Only imports are seen.** A test that starts the program as a new process, reads source files,
  talks to a server that loads the code, or depends on what an earlier test left behind is not
  connected. Name such tests with `always`.
- Data files that the code reads are only covered by your rules. A rule that says "no test" is
  believed.
- A search path set up outside the files (a `.pth` file, an environment variable, a setting of the
  test runner) must be given as `roots`. A name found nowhere is taken for an installed package.
  Installed copies of the project itself must point at the sources.
- Loading through other names, such as `getattr(importlib, ...)`, a function of a library that
  takes a module name in a string, or compiled extensions, is not recognised.
- Plugins of the test runner that are installed or named on its command line are not edges. Give
  them a rule.
- Test files are chosen by name; pass `is_test` for other conventions. Tests inside documentation
  or modules are not seen.
- Files are parsed with the running Python; newer syntax makes a file unknown.

## Tests

`tests/measurement/affected_tests` compares the selection on random projects with a reference that
knows from their making who loads whom, compares the graph with what the interpreter really loads,
and covers every kind of import, unknown files, deleted and renamed files, rules and the reasons.
