"""Remove titles from names, and find patterns that match nothing."""

from __future__ import annotations

import re

from velopt.indexing.empty_match_pattern import baseline, find_empty_matches, safe_remove_pattern

TITLES = (r"\bProf\. ", r"\bDr\. ", r"\bM\.A\. ")


def main() -> None:
    text = "Prof. Dr. Ada North met Dr. Ben East and M.A. Cleo West"
    for name, pattern in (
        ("every part optional", baseline.optional_parts_pattern(TITLES)),
        ("at least one part", safe_remove_pattern(TITLES)),
    ):
        cleaned, count = pattern.subn("", text)
        print(f"{name:<20} {count:>3} substitutions: {cleaned}")
    patterns: list[str | re.Pattern[str]]
    patterns = [r"\d+", r"\d*", r"(?:a|b)?", re.compile(r"\bx\b"), r"(?=x)"]
    print(f"can match nothing: {find_empty_matches(patterns)}")


if __name__ == "__main__":
    main()
