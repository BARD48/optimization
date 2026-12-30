"""A worker is killed with a job in its hands, starts again and goes on without waiting."""

from __future__ import annotations

from velopt.reliability.own_lease_recovery import OwnedJobs, Superseded


def main() -> None:
    with OwnedJobs(":memory:", lease=600) as jobs:
        for name in ("page 1", "page 2", "page 3"):
            jobs.put(name)
        worker, freed = jobs.start("worker-0")
        other, _ = jobs.start("worker-1")
        lost, foreign = jobs.take(worker), jobs.take(other)
        assert lost is not None and foreign is not None
        print(f"{worker} holds {lost.payload!r}; {other.name} holds {foreign.payload!r}")

        print("worker-0 is killed and starts again")
        again, freed = jobs.start("worker-0")
        print(f"{again}: {freed} job of its former life is free, long before the lease ends")
        job = jobs.take(again)
        assert job is not None
        print(f"it gets {job.payload!r} back, attempt {job.attempts}")
        jobs.finish(job, "done")

        try:
            jobs.finish(lost, "written by a process that did not die after all")
        except Superseded as error:
            print(f"the former life is refused: {error}")
        jobs.finish(foreign, "done")
        print(f"the other worker was not disturbed: {jobs.state(foreign.id)}")


if __name__ == "__main__":
    main()
