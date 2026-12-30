"""The same jobs, counted in several places and counted once."""

from __future__ import annotations

from velopt.concurrency.effect_reason.benchmark import SUITE, make_jobs


def main() -> None:
    jobs = make_jobs(300, seed=3)
    usual, once = (variant.run(jobs) for variant in SUITE.variants)
    print(f"{len(jobs)} jobs that end in five different ways\n")
    print(f"{'':24}{'really':>8}{'scattered':>11}{'once':>8}")
    for end, number in once.counted.items():
        print(f"{end:24}{once.truth.get(end, 0):8}{usual.counted[end]:11}{number:8}")
    print(
        f"{'sum':24}{sum(once.truth.values()):8}"
        f"{sum(usual.counted.values()):11}{sum(once.counted.values()):8}"
    )


if __name__ == "__main__":
    main()
