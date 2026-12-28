"""Five results for a filter that few rows pass."""

from __future__ import annotations

from velopt.indexing.widening_fetch import baseline, first_k_matching


def main() -> None:
    def fetch(after: int | None, limit: int) -> tuple[list[int], int | None]:
        """Numbers in order; the cursor is the last number seen."""
        start = 0 if after is None else after + 1
        rows = list(range(start, min(start + limit, 2_000)))
        print(f"  fetch(after={after}, limit={limit})")
        return rows, rows[-1] if start + limit < 2_000 else None

    def keep(number: int) -> bool:
        return number % 40 == 39

    print("three times k:")
    short = baseline.fixed_overfetch(fetch, keep, 5)
    print(f"  {short.items}, {short.ending}")
    print("widening:")
    found = first_k_matching(fetch, keep, 5)
    print(f"  {found.items}, {found.ending}, {found.fetched} rows in {found.fetches} fetches")
    print("widening with a cap:")
    capped = first_k_matching(fetch, keep, 5, cap=100)
    print(f"  {capped.items}, {capped.ending}")


if __name__ == "__main__":
    main()
