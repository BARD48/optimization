"""Read a generated text that gets stuck, and one that only looks repetitive."""

from __future__ import annotations

from velopt.documents.repetition_stop import read_until_loop
from velopt.documents.repetition_stop.benchmark import chunks

TABLE = "| name | count |\n|------|-------|\n" + "".join(f"| item | {n} |\n" for n in range(90))


def main() -> None:
    stuck = "The invoice lists three items." + " Thank you for your order." * 2000
    for label, whole in (("a stuck text", stuck), ("a long table", TABLE), ("a line", "-" * 80)):
        result = read_until_loop(chunks(whole))
        print(f"{label}: read {result.characters_read:,} of {len(whole):,} characters")
        if result.loop:
            print(f"  loop from {result.loop.start}, every {result.loop.period} characters")
            print(f"  kept: {result.text!r}")
        else:
            print(f"  no loop, all kept: {result.text == whole}")


if __name__ == "__main__":
    main()
