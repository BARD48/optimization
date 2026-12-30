"""A report whose callers mostly read its title."""

from __future__ import annotations

import json

from velopt.io.opt_in_parts import UnknownPart, requested_parts

SALES = [{"day": day, "sold": day * 7 % 40} for day in range(1, 366)]
built: list[str] = []


def history() -> list[dict[str, int]]:
    built.append("history")
    return SALES


def drawing() -> str:
    built.append("drawing")
    return "\n".join("#" * row["sold"] for row in SALES)


def answer(wanted: str | None) -> str:
    """What a handler would do with ``?parts=...`` from the address."""
    result = requested_parts(
        {"title": lambda: "Sales", "total": lambda: sum(row["sold"] for row in SALES)},
        {"history": history, "drawing": drawing},
        wanted,
    )
    return json.dumps({**result.parts, "left_out": result.left_out})


def main() -> None:
    for wanted in ("", "history", None):
        built.clear()
        body = answer(wanted)
        print(f"parts={wanted!r:9}  {len(body):6} characters, heavy parts built: {built}")
    print(answer(""))
    try:
        answer("histori")
    except UnknownPart as error:
        print(f"parts='histori': {error}")


if __name__ == "__main__":
    main()
