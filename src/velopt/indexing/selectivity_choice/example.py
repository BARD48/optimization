"""Ask for a common, a middling and a rare label, and see which way is taken."""

from __future__ import annotations

from velopt.indexing.selectivity_choice import AdaptiveLookup


def labels(number: int) -> list[str]:
    found = ["open" if number % 10 else "closed"]
    if number % 97 == 0:
        found.append("urgent")
    if number == 4_321:
        found.append("odd")
    return found


def main() -> None:
    tickets = AdaptiveLookup((number, labels(number)) for number in range(10_000))
    for label in ("open", "closed", "urgent", "odd", "unknown"):
        found = tickets.newest(label, 3)
        print(f"{label:<8} share {found.share:7.2%}  {found.path:<5}  {found.items}")
    tickets.touch(4_365)
    print(f"after touching 4365: {tickets.newest('urgent', 3).items}")
    both = [tickets.newest("urgent", 3, path=path).items for path in ("probe", "scan")]
    print(f"both ways agree: {both[0] == both[1]}")


if __name__ == "__main__":
    main()
