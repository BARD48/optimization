"""Each update drops a line, every check passes, and the cap brings the lines back."""

from __future__ import annotations

from velopt.caching.reuse_streak_cap import ReuseChain

LINES = [f"point {n}" for n in range(1, 10)]


def _derive(previous: list[str], count: int) -> list[str] | None:
    value = [*previous[1:], LINES[count - 1]]  # loses the oldest line
    return value if len(value) >= len(previous) else None


def main() -> None:
    chain = ReuseChain(lambda count: LINES[:count], _derive, max_reuses=2)
    for count in range(3, 10):
        answer = chain.get("notes", count)
        print(f"{count} lines in the source, {len(answer.value)} in the result ({answer.reason})")


if __name__ == "__main__":
    main()
