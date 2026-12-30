"""Workers that empty the same queue at the same time."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from velopt.bench import Suite, Variant
from velopt.database._postgres import scratch, unavailable


@dataclass(frozen=True)
class Load:
    jobs: int
    workers: int


@dataclass(frozen=True)
class Outcome:
    done: list[str]
    empty_answers: int


@dataclass
class State:
    schema: Any
    connections: list[Any]


def _setup(load: Load) -> State:
    from velopt.database.skip_locked_queue import optimized

    schema = scratch()
    db = schema.__enter__()
    connections = [db.connect() for _ in range(load.workers)]
    optimized.create_queue(connections[0])
    connections[0].execute(
        "INSERT INTO job (payload, priority)"
        " SELECT 'job-' || n, n %% 3 FROM generate_series(1, %s) n",
        (load.jobs,),
    )
    return State(schema, connections)


def _teardown(state: State) -> None:
    for connection in state.connections:
        connection.close()
    state.schema.__exit__(None, None, None)


def _variant(skip: bool) -> Callable[[State], Outcome]:
    def run(state: State) -> Outcome:
        from velopt.database.skip_locked_queue import baseline, optimized

        claim = optimized.claim if skip else baseline.claim
        done: list[str] = []
        empty: list[int] = []
        first = state.connections[0]
        first.execute("UPDATE job SET done_at = NULL, lease_until = NULL, attempts = 0")

        def work(connection: Any) -> None:
            while True:
                jobs = claim(connection)
                for job in jobs:
                    done.append(job.payload)
                    optimized.finish_job(connection, job)
                if not jobs:
                    left = connection.execute(
                        "SELECT EXISTS (SELECT 1 FROM job WHERE done_at IS NULL)"
                    ).fetchone()
                    if not left[0]:
                        return
                    empty.append(1)

        threads = [threading.Thread(target=work, args=(c,)) for c in state.connections]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        return Outcome(sorted(done), len(empty))

    return run


SUITE = Suite(
    technique="database.skip_locked_queue",
    variants=(
        Variant("for update", _variant(False), _setup, _teardown, unavailable),
        Variant("skip locked", _variant(True), _setup, _teardown, unavailable),
    ),
    datasets={
        "small": lambda: Load(jobs=12, workers=4),
        "medium": lambda: Load(jobs=80, workers=8),
        "large": lambda: Load(jobs=200, workers=16),
    },
    equivalent=lambda a, b: a.done == b.done,
    observe=lambda outcome: {"done": len(outcome.done), "empty_answers": outcome.empty_answers},
    notes="empty_answers: claims that returned nothing before all jobs were done",
)
