# Only what a change can break

`indexing.affected_only`

## Problem

Every change starts all checks, exports or builds, although most of them do not touch what was
changed. The time grows with the project instead of with the change.

## When to use it

- There are many independent jobs, each of which uses a small part of the files.
- What uses what is known: from imports, from a build tool, or recorded while the jobs ran.

## Approach

Follow the map of dependencies backwards from the changed paths, and run the jobs that are reached.
Whenever the map cannot give a safe answer, run everything. Run everything now and then anyway, so
that a hole in the map does not stay unnoticed.

## Baseline implementation

[baseline.py](baseline.py) selects all jobs.

## Optimized implementation

[optimized.py](optimized.py):

1. Checks the map: each path that is named must have an entry of its own, each job must have a path.
2. Turns "uses" into "is used by".
3. Walks from the changed paths to everything that uses them. Each path is visited once, so circles
   do no harm.
4. Selects the jobs that have a visited path, and says how many or why it chose all.

## Usage

```python
from velopt.indexing import DependencyMap, affected_jobs

project = DependencyMap(
    uses={"a.py": [], "b.py": ["a.py"], "c.py": [], "t1.py": ["b.py"], "t2.py": ["c.py"]},
    jobs={"test b": ["t1.py"], "test c": ["t2.py"]},
)
assert affected_jobs(["a.py"], project).jobs == ("test b",)

chosen = affected_jobs(["settings.toml"], project)  # not in the map
assert chosen.full and chosen.jobs == ("test b", "test c")
```

| Argument | Meaning |
|---|---|
| `changed` | added, changed and deleted paths; both names of a renamed file; `None` if unknown |
| `runs_since_full`, `full_every` | a full run at least every so many runs |
| `seconds_since_full`, `full_after` | a full run when the last one is so long ago |

After a full run, compare the jobs that failed with what `affected_jobs` would have chosen. A
failed job outside of it shows a dependency that is missing in the map.

## Benchmark

```bash
velopt bench indexing.affected_only --quick
```

A made-up project goes through a series of changes. After every change the results of all jobs must
be the same as if all had been run; `jobs_run` counts the work.

## Time complexity

O(paths + dependencies) for each selection, including the check of the map, and then only the
affected jobs.

## Space complexity

O(paths + dependencies) while the function runs.

## Trade-offs

- A change to something that everything uses still runs everything.
- If the jobs are quick, making and storing the map costs more than it saves.
- Only full runs find jobs that fail for a reason outside of the files, such as the date.

## Limitations

- **The map decides.** Files opened by a computed name, environment variables, installed packages
  and services are unknown to it. Put the lock file and the settings into the map as paths that all
  jobs use, or leave them out, which selects everything as well.
- Make the map from the state before or after the change that has the deleted paths in it; a deleted
  path that is missing counts as unknown and selects everything.
- Paths are compared as text. Upper and lower case differ.
- A damaged map is never an error: it selects everything, and `reason` says why.
- `ValueError` for `full_every` below 1 and a negative `full_after`. No state is kept, so threads
  may call it at the same time.

## Tests

`tests/indexing/affected_only` compares with a slow check of every job's own dependencies on random
maps with circles, and covers unknown and deleted paths, damaged maps, and full runs by number and
by age.
