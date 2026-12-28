"""Repair ampersands by both ways, and try a rule that never comes to an end by starting over."""

from __future__ import annotations

import re

from velopt.indexing.forward_replace import Repair, baseline, replace_forward

BARE = re.compile(r"&(?!\w+;)")


def bare_ampersand(text: str, position: int) -> Repair | None:
    match = BARE.search(text, position)
    return Repair(*match.span(), "&amp;") if match else None


def any_ampersand(text: str, position: int) -> Repair | None:
    """A rule with a mistake: what it inserts holds an ampersand again."""
    at = text.find("&", position)
    return Repair(at, at + 1, "&amp;") if at >= 0 else None


def main() -> None:
    text = "salt & pepper &amp; fish & chips"
    fixed, count = replace_forward(text, bare_ampersand)
    print(f"{count} repairs: {fixed}")
    print(
        f"same as starting over: {baseline.replace_with_restart(text, bare_ampersand)[0] == fixed}"
    )
    try:
        baseline.replace_with_restart(text, any_ampersand, most=1000)
    except RuntimeError as error:
        print(f"the faulty rule, starting over: {error}")
    fixed, count = replace_forward(text, any_ampersand)
    print(f"the faulty rule, going forward: {count} repairs: {fixed}")


if __name__ == "__main__":
    main()
