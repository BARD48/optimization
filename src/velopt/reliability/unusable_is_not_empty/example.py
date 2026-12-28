"""Four answers of a search service, and what the user is told."""

from __future__ import annotations

import json
from typing import Any

from velopt.reliability.unusable_is_not_empty import interpret, resolve


def parse(raw: str) -> list[Any]:
    found: list[Any] = json.loads(raw)["results"]
    return found


def close_brackets(raw: str, reason: str) -> str:
    return raw + "]}"


def main() -> None:
    for raw in ('{"results": ["tea", "cup"]}', '{"results": []}', '{"results": ["tea"', "busy"):
        outcome = interpret(raw, parse, repair=close_brackets, max_repairs=1)
        told = resolve(
            outcome,
            ok=lambda items: f"{len(items)} found",
            empty=lambda: "nothing matches",
            unusable=lambda reason: "search is not working, please try later",
        )
        print(f"{raw:<28} log: {outcome!s:<38} user: {told}")


if __name__ == "__main__":
    main()
