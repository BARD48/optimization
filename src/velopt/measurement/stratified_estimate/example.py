"""Scanned pages are 2 in 100 and fail often. What is the overall failure rate, and theirs?"""

from __future__ import annotations

import random

from velopt.measurement.stratified_estimate import baseline, stratified_rate


def pages(count: int, seed: int = 1) -> dict[str, list[bool]]:
    """Whether each page fails, by kind: text rarely, scans often."""
    pick = random.Random(seed)
    return {
        "text": [pick.random() < 0.01 for _ in range(count * 98 // 100)],
        "scan": [pick.random() < 0.40 for _ in range(count * 2 // 100)],
    }


def main() -> None:
    strata = pages(20_000)
    everything = strata["text"] + strata["scan"]
    result = stratified_rate(strata, bool, per_stratum=100)
    scans_seen: list[int] = []

    def look(number: int) -> bool:
        if number >= len(strata["text"]):
            scans_seen.append(number)
        return everything[number]

    uniform = baseline.uniform_rate(range(len(everything)), look, sample=result.measured)
    print(f"true rate: {sum(everything) / len(everything):.2%}")
    print(
        f"uniform sample of {uniform.measured}: {uniform.rate:.2%} "
        f"({uniform.low:.2%} to {uniform.high:.2%}), scans among them: {len(scans_seen)}"
    )
    print(f"stratified: {result.rate:.2%} ({result.low:.2%} to {result.high:.2%})")
    for name, stratum in result.strata.items():
        print(f"  {name}: {stratum.hits} of {stratum.drawn} fail, share {stratum.weight:.0%}")


if __name__ == "__main__":
    main()
