"""Is a cache for the answers of a made-up search worth building?"""

from __future__ import annotations

import random

from velopt.measurement.cache_value_bound import break_even, cache_ceiling


def main() -> None:
    pick = random.Random(2)
    weights = [1 / (rank + 1) ** 0.8 for rank in range(3000)]
    log = [
        (second, pick.randrange(200), question)
        for second, question in enumerate(pick.choices(range(3000), weights, k=5000))
    ]
    times = [second for second, _, _ in log]
    questions = [question for _, _, question in log]
    private = [(user, question) for _, user, question in log]

    def show(title: str, share: float | None) -> None:
        print(f"  {title:42} {share or 0:6.1%}")

    print("at best a cache could answer this share of the requests:")
    everybody = cache_ceiling(questions, sizes=[100, 1000])
    show("answers shared by everybody", everybody.share())
    show("  with room for 1000 answers", everybody.share(1000))
    show("  with room for 100 answers", everybody.share(100))
    hour = cache_ceiling(questions, times=times, lifetime=600)
    show("  valid for ten minutes", hour.share())
    show("answers only for the user who asked", cache_ceiling(private).share())

    print("it starts to save time from this hit ratio on:")
    show("answer 50 ms, lookup 2 ms", break_even(compute=50, lookup=2))
    show("and a check of the user's rights, 20 ms", break_even(compute=50, lookup=2, check=20))
    print(
        "  answer 3 ms, lookup 2 ms, storing 2 ms     never:",
        break_even(compute=3, lookup=2, store=2, check=1),
    )


if __name__ == "__main__":
    main()
