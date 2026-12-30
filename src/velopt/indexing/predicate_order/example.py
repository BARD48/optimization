"""Three conditions in an unlucky order, and what the chain makes of them."""

from __future__ import annotations

from collections import Counter

from velopt.indexing.predicate_order import PredicateChain, baseline


def main() -> None:
    calls: Counter[str] = Counter()

    def is_prime(number: int) -> bool:
        calls["is_prime"] += 1
        return number > 1 and all(number % d for d in range(2, int(number**0.5) + 1))

    def is_large(number: int) -> bool:
        calls["is_large"] += 1
        return number > 100_000

    def ends_in_7(number: int) -> bool:
        calls["ends_in_7"] += 1
        return number % 10 == 7

    numbers = range(100_000, 104_000)
    conditions = [is_prime, is_large, ends_in_7]
    usual = baseline.matching(numbers, conditions)
    print(f"as written: {len(usual)} numbers, {calls['is_prime']} expensive tests")
    calls.clear()
    chain = PredicateChain(conditions)
    found = list(filter(chain, numbers))
    names = [conditions[place].__name__ for place in chain.order]
    print(f"adaptive:   {len(found)} numbers, {calls['is_prime']} expensive tests")
    print(f"same numbers: {found == usual}")
    print(f"asked first at the end: {names[0]}")


if __name__ == "__main__":
    main()
