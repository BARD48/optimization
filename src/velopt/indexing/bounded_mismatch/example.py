"""Compare fingerprints and count how many elements each way looks at."""

from __future__ import annotations

from velopt.indexing.bounded_mismatch import baseline, within_mismatches


class Counted(int):
    """A number that counts how often it is compared."""

    compared = 0

    def __ne__(self, other: object) -> bool:
        Counted.compared += 1
        return int(self) != other

    __hash__ = int.__hash__


def main() -> None:
    original = [Counted(n % 7) for n in range(200)]
    copy = [int(n) for n in original]
    copy[50] = 9
    stranger = [9 - n for n in copy]
    print("pair       limit  within  elements compared")
    for name, other in (("copy", copy), ("stranger", stranger)):
        for title, function in (("counts all", baseline.within_mismatches), ("stops", None)):
            Counted.compared = 0
            answer = (function or within_mismatches)(original, other, 3)
            print(f"{name:<10} {3:>5}  {answer!s:<6}  {Counted.compared:>3}  ({title})")


if __name__ == "__main__":
    main()
