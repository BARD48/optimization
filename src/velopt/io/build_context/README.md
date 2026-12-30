# Build context

`io.build_context`

## Problem

Before an image is built, the builder receives the folder of the project: with the local
environment, the history of the repository, caches, logs, test data and the file with the
passwords. That takes time at every build, changes invalidate layers for no reason, and secrets
end up where nobody looks for them.

## When to use it

- Images are built from a folder that people also work in.
- You write or review a `.dockerignore` file and want to know what it does, without a build.
- A check in continuous integration should fail when the context grows or a secret gets in.

## Approach

Apply the patterns as the builder does, but only make a list. Check three things on it: every
required file is there, the total is below a limit, and no name looks like a secret.

## Baseline implementation

[baseline.py](baseline.py) lists the whole folder, which is what is sent without patterns.

## Optimized implementation

[optimized.py](optimized.py):

1. Turns each line into a regular expression for the whole path. Whatever is outside of the subset
   below is an error, not a silent difference from the builder.
2. Walks through the folder. For each path the last line that matches it, or a folder above it,
   decides.
3. Does not enter an excluded folder, unless a later `!` line could bring back something in it.
4. Compares the result with `required`, `max_bytes` and `SECRET_NAMES`.

The supported subset of the ignore file:

| Line | Meaning |
|---|---|
| `# text`, empty | skipped |
| `build`, `/build`, `build/` | a file or folder of this name in the root, with everything in it |
| `*.log`, `a?c` | `*`: any characters, `?`: one character, but never `/` |
| `**/cache` | `**` as a whole part: any number of folders, also none |
| `!data/small` | brings back what an earlier line has excluded; the last matching line decides |

## Usage

```python
import tempfile
from pathlib import Path

from velopt.io import context_report

with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    (root / "app").mkdir()
    (root / "app" / "main.py").write_text("print('hello')")
    (root / ".env").write_text("PASSWORD=x")
    (root / "debug.log").write_text("x" * 10_000)

    report = context_report(root, ["*.log"], required=["app/main.py"], max_bytes=5_000)
    print(dict(report.files), report.problems)
    better = context_report(root, ["*.log", ".env"], required=["app/main.py"], max_bytes=5_000)
    print(dict(better.files), better.problems)
```

Pass the text of a file with `Path(".dockerignore").read_text()`. In a check, stop if
`report.problems` is not empty.

| Name | Meaning |
|---|---|
| `files`, `total_bytes`, `by_entry()` | what is sent, and which entries of the root weigh most |
| `excluded` | what is not sent, with the line that decided |
| `missing`, `suspicious` | required files that are not sent; names that look like secrets |
| `IgnoreRules(lines).excluded_by(path)` | the deciding line for one path |

## Benchmark

```bash
velopt bench io.build_context --quick
```

A made-up project is listed as a whole and with patterns. The second list must be a part of the
first and hold every needed file. `bytes_sent` is what the builder would receive.

## Time complexity

O(p × r) for p paths that are looked at and r lines. Excluded folders are not entered, so p is
usually far below the number of files.

## Space complexity

O(p) for the report.

## Trade-offs

- With many patterns and nothing excluded, it takes longer than a plain list of the folder.
- A list of what is allowed (`*`, then `!src`) is safer than a list of what is not, because new
  things stay out by themselves. It must be extended for every new part of the build.
- A builder that asks for single files as it needs them sends less even without patterns. The
  check for secrets remains useful.

## Limitations

- **It checks names, not contents.** A password in a file called `notes.txt` is not found, and a
  harmless `secrets.py` is reported. Pass your own `secret_names` if needed.
- `ValueError` for brackets, backslashes, `..`, and `**` together with other characters in one
  part. The builder knows some of these; this module does not guess.
- Letters are compared as they are written, also on systems that ignore their case.
- Symbolic links are listed as such and not followed. Folders without files are not listed.
- Archives are not made, so the size is the sum of the files, without headers or compression.
- `OSError` if a folder cannot be listed. Synchronous, no state, safe for threads.

## Tests

`tests/io/build_context` checks a table of patterns and paths, random patterns against a second,
simpler implementation, that excluded folders are not entered, required files, limits, secrets,
links and errors.
