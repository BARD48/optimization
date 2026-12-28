"""Three requests of one person, and three requests of three people."""

from __future__ import annotations

from velopt.caching.distinct_requesters import AdmitAfterDistinct


def main() -> None:
    now = 0.0
    gate = AdmitAfterDistinct(needed=3, window=60, clock=lambda: now)
    for key, caller in (
        ("my contract", "ann"),
        ("my contract", "ann"),
        ("my contract", "ann"),
        ("opening hours", "ann"),
        ("opening hours", "bob"),
        ("opening hours", None),
        ("opening hours", "cat"),
        ("opening hours", "bob"),
    ):
        answer = "share it" if gate.admit(key, caller) else "do not share"
        print(f"{key:14} {caller!s:5} {answer}")
    now = 61.0
    answer = "share it" if gate.admit("opening hours", "ann") else "do not share"
    print(f"a minute later {'ann':5} {answer}")


if __name__ == "__main__":
    main()
