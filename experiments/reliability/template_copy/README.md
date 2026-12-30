# Template copy

`reliability.template_copy`

An experiment: safe to run, but not recommended as a rule. See Trade-offs.

## Problem

A tool sets itself up at its first run: a profile, a cache, a small database. Jobs that must not
influence each other each get an empty folder, so the tool goes through its first run every time.

## When to use it

- The first run computes or downloads a lot and leaves few files behind.
- Jobs change the folder, so they cannot share one.

## Approach

Let the first run happen once, into a template. Give each job a private copy of it and delete the
copy afterwards. Make a new template when the version of the tool changes.

## Baseline implementation

[baseline.py](baseline.py) gives each job an empty folder and initialises it.

## Optimized implementation

[optimized.py](optimized.py):

1. The template is built in a private place and moved in with one rename, together with a digest of
   every file. If two processes build at once, the later one uses what is there.
2. When a store first uses a template, all of it is read and compared with the digests. Before each
   copy, names, sizes and times are compared. A template that does not match is built again.
3. `copy()` copies the files into a folder that belongs to one `with` block and is deleted after it.
   A template with links is refused, since copies would share what they point to.
4. Each store holds a lock on a file as long as its process lives. The next store that is opened
   deletes the folders whose lock is free, which are those of killed processes.

## Usage

```python
import tempfile
from pathlib import Path
from experiments.reliability.template_copy import TemplateStore


def first_run(folder: Path) -> None:
    (folder / "profile.ini").write_text("language = en\n")


with tempfile.TemporaryDirectory() as root:  # in a service: a fixed folder
    with TemplateStore(root, first_run, version="tool 2.1") as store:
        for job in range(3):
            with store.copy() as folder:
                (folder / "profile.ini").write_text(f"job = {job}\n")
        print("first runs:", store.builds)
```

Experiments are not part of the installed package; run this from a checkout.

## Benchmark

```bash
velopt bench reliability.template_copy --quick
```

Jobs need a folder of many small files, each of which takes a little computing. Both variants must
give the same results. `initialised` counts the first runs. The time shows whether that helped.

## Time complexity

O(files) looks and O(bytes) copying per job, against one initialisation per job. The first use in
each process also reads the whole template.

## Space complexity

One template per version, and one copy per job that is running.

## Trade-offs

Why it is not recommended:

- Creating a small file costs about the same whether its content is computed or copied. With many
  small files the copy takes as long as the first run, and the checks come on top.
- It pays only when the first run computes or downloads far more than it writes. Then the tool can
  often be told to use a shared, read-only cache, which needs no copy at all.
- File systems with cheap copies, or container layers, do the same with less code.
- A template keeps what the first run wrote, such as times, paths and random identifiers. A tool
  that relies on them being unique misbehaves.

## Limitations

- `version` must change whenever the result of `build` would. Nothing else triggers a new template,
  except damage.
- Between two copies only names, sizes and times are looked at. A change that keeps all three is
  found by the next store.
- Templates of old versions stay until you delete them from `<root>/templates`.
- `ValueError` for a template with links. Errors of `build` are passed on, and no template is left.
- If a copy cannot be deleted because a file in it is still open, the next store deletes it.
- The lock needs a local file system. Threads can share a store; the calls block on the disk.

## Tests

`tests/experiments/reliability/template_copy` damages templates in several ways, kills a process and
looks at the sweep, runs jobs at the same time from two stores, lets a build fail, and plants links.
