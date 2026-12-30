"""More jobs than a small service can do, with one queue and with a gate at the door."""

from __future__ import annotations

from velopt.concurrency.continuations_first.benchmark import SUITE, make_jobs


def main() -> None:
    jobs = make_jobs(200, seed=7)
    print(f"{len(jobs)} jobs of {len(jobs[0].seconds)} steps, more than there is time for")
    for variant in SUITE.variants:
        outcome = variant.run(jobs)
        midway = [steps for steps in outcome.refused.values() if steps]
        print(f"\n{variant.name}")
        print(f"  finished:                {len(outcome.finished):4}")
        print(f"  refused at the door:     {len(outcome.refused) - len(midway):4}")
        print(
            f"  refused after some work: {len(midway):4}, with {sum(midway)} steps done for nothing"
        )


if __name__ == "__main__":
    main()
