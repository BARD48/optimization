"""How many of the true neighbours does the search by signs find?"""

from __future__ import annotations

from experiments.vectors.binary_rescore import SignIndex, baseline, benchmark


def main() -> None:
    k = benchmark.K
    case = benchmark.grouped(2000, 96)
    index = SignIndex(case.vectors)
    print(f"{len(case.vectors)} vectors, {len(case.queries)} queries, {k} neighbours each")
    print("pool   share of the true neighbours found")
    for pool in (10, 50, 200, 2000):
        answers = [index.search(query, k, pool=pool) for query in case.queries]
        print(f"{pool:4}   {benchmark.recall(benchmark.Found(answers, case)):.2f}")
    query = case.queries[0]
    same = index.search(query, k, pool=2000) == baseline.search(case.vectors, query, k)
    print(f"with all vectors in the pool, the result is that of an exact scan: {same}")


if __name__ == "__main__":
    main()
