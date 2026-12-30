"""The number of open orders per customer, with an expiry time and with dependencies."""

from __future__ import annotations

from functools import partial

from velopt.caching.dependency_validation import ChangeLog, DependencyCache, Reads
from velopt.caching.dependency_validation.baseline import ExpiringAnswers


def main() -> None:
    orders = {1: "ada", 2: "ada", 3: "bob"}
    log = ChangeLog()
    cache: DependencyCache[int] = DependencyCache(log)
    expiring: ExpiringAnswers[int] = ExpiringAnswers(ttl=60)

    def count(customer: str) -> int:
        return sum(owner == customer for owner in orders.values())

    def checked(customer: str) -> int:
        def compute(reads: Reads) -> int:
            reads.topic(customer)  # which orders this customer has
            return count(customer)

        return cache.get("shop", customer, compute)

    def show(title: str) -> None:
        answers = [
            f"{name}: {expiring.get('shop', name, partial(count, name))} / {checked(name)}"
            for name in ("ada", "bob")
        ]
        print(f"{title:<24}{', '.join(answers)}")

    print("open orders, with an expiry time / with dependencies")
    show("at the start")
    orders[4] = "ada"
    log.record("shop", 4, topics=("ada",))
    show("ada has a new order")
    del orders[3]
    log.record("shop", 3, topics=("bob",), deleted=True)
    show("bob's order is deleted")
    print(f"counters: {cache.stats()}")


if __name__ == "__main__":
    main()
