"""Draw a small and a larger sample of the same documents, on two days."""

from __future__ import annotations

from velopt.measurement.nested_sample import NestedSampler
from velopt.measurement.nested_sample.baseline import RandomSampler


def main() -> None:
    ids = [f"document-{number}" for number in range(10_000)]
    print("10,000 documents, a sample of 2 % and one of 10 %, on two days")
    for name, make in (
        ("random numbers", RandomSampler),
        ("digests of the ids", NestedSampler),
    ):
        small, large, tomorrow = (set(make(share).pick(ids)) for share in (0.02, 0.10, 0.10))
        print(f"\n{name}: {len(small)} and {len(large)} documents")
        print(f"  of the small sample, {len(small & large)} are in the large one")
        print(f"  of the large sample, {len(large & tomorrow)} are chosen again the next day")
    other = set(NestedSampler(0.10, salt="second study").pick(ids))
    first = set(NestedSampler(0.10).pick(ids))
    print(f"\nwith another salt: {len(other)} documents, {len(first & other)} of them the same")


if __name__ == "__main__":
    main()
