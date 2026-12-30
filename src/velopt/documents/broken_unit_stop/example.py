"""Read structured text that loses its way, and a long table that only looks monotonous."""

from __future__ import annotations

from velopt.documents.broken_unit_stop import BrokenUnitGuard, read_until_broken
from velopt.documents.broken_unit_stop.benchmark import chunks, lines_of, lost, page

TABLE = "[[table]]" + "".join(f"[[row]]item | {n}[[/row]]" for n in range(500)) + "[[/table]]"


def main() -> None:
    sound = page(20)
    for label, whole in (
        ("a sound page", sound),
        ("a long table", TABLE),
        ("a lost page", lost(sound, 20_000)),
        ("an early end", sound[: len(sound) * 2 // 3]),
    ):
        result = read_until_broken(chunks(whole), BrokenUnitGuard(place=lines_of))
        print(f"{label}: read {result.characters_read:,} of {len(whole):,} characters")
        if result.broken:
            print(f"  {result.broken.reason}; {len(result.text):,} characters are sound")
        else:
            print("  nothing wrong")


if __name__ == "__main__":
    main()
