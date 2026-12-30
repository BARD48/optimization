"""A project of many files and checks goes through a series of changes."""

from __future__ import annotations

import random
from collections.abc import Callable
from hashlib import blake2b
from typing import NamedTuple

from velopt.bench import Suite, Variant
from velopt.indexing.affected_only import baseline
from velopt.indexing.affected_only.optimized import DependencyMap, Selection, affected_jobs


class Project(NamedTuple):
    map: DependencyMap
    contents: dict[str, int]
    changes: list[list[str]]
    work: int


class Outcome(NamedTuple):
    history: list[tuple[tuple[str, str], ...]]  # after each change, the result of every job
    jobs_run: int


def make(files: int, jobs: int, changes: int, work: int) -> Project:
    """Files use files with a lower number, mostly near ones, as modules of an area do."""
    pick = random.Random(files)
    names = [f"src/part{number // 10}/file{number}.py" for number in range(files)]
    uses = {
        name: sorted({names[pick.randrange(max(0, n - 9), n)] for _ in range(pick.randint(0, 2))})
        if n % 10
        else []
        for n, name in enumerate(names)
    }
    checks = {f"check{n}": [names[n * files // jobs]] for n in range(jobs)}
    series = [pick.sample(names, pick.choice((1, 1, 2))) for _ in range(changes)]
    return Project(DependencyMap(uses, checks), dict.fromkeys(names, 0), series, work)


def _check(project: Project, job: str, contents: dict[str, int]) -> str:
    """Stands for a test run: its result depends on all files it uses, directly or not."""
    seen, waiting = set(project.map.jobs[job]), list(project.map.jobs[job])
    while waiting:
        for path in project.map.uses[waiting.pop()]:
            if path not in seen:
                seen.add(path)
                waiting.append(path)
    text = "".join(f"{path}={contents[path]};" for path in sorted(seen)).encode()
    digest = blake2b(digest_size=8)
    for _ in range(project.work):
        digest.update(text)
    return digest.hexdigest()


def _with(select: Callable[[list[str], DependencyMap], Selection]) -> Callable[[Project], Outcome]:
    def run(project: Project) -> Outcome:
        contents = dict(project.contents)
        results = {job: _check(project, job, contents) for job in project.map.jobs}
        history, count = [], len(results)
        for changed in project.changes:
            for path in changed:
                contents[path] += 1
            chosen = select(changed, project.map).jobs
            for job in chosen:
                results[job] = _check(project, job, contents)
            count += len(chosen)
            history.append(tuple(results.items()))
        return Outcome(history, count)

    return run


SUITE = Suite(
    technique="indexing.affected_only",
    variants=(
        Variant("all jobs", _with(baseline.all_jobs)),
        Variant("affected jobs", _with(affected_jobs)),
    ),
    datasets={
        "small": lambda: make(60, 20, 10, 50),
        "medium": lambda: make(300, 100, 15, 100),
        "large": lambda: make(1000, 300, 15, 200),
    },
    equivalent=lambda expected, result: expected.history == result.history,
    observe=lambda outcome: {"jobs_run": outcome.jobs_run},
    notes="the results of all jobs are compared after every single change",
)
