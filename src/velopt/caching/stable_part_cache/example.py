"""A new row shows at once, and the slow decision is made once."""

from __future__ import annotations

from velopt.caching.stable_part_cache import StablePartCache


def main() -> None:
    rows = {"sales": ["monday"]}
    made: list[str] = []

    def decide(report: str) -> str:
        made.append(report)
        return f"{report} as a table"

    cache: StablePartCache[str, str, str, list[str], str]
    cache = StablePartCache(decide, lambda report: list(rows[report]), lambda d, f: f"{d}: {f}")
    print(cache.get("sales", "sales").value)
    rows["sales"].append("tuesday")
    second = cache.get("sales", "sales")
    print(second.value)
    print(f"decided {len(made)} time, second time from the cache: {second.decision_cached}")


if __name__ == "__main__":
    main()
