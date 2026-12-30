"""The same question from two people who may see different notes."""

from __future__ import annotations

from velopt.indexing.partitioned_search import PartitionedIndex

NOTES = {
    1: ("budget for the summer festival", None),
    2: ("festival programme and stage plan", None),
    3: ("secret festival budget with the final figures", ["ann"]),
    4: ("garden plan", None),
}


def main() -> None:
    index = PartitionedIndex()
    for number, (text, readers) in NOTES.items():
        index.put(number, text.split(), readers)

    def ask(caller: str) -> list[tuple[int, float]]:
        found = index.search(["festival", "budget"], 3, caller)
        shown = [(number, round(score, 3)) for number, score in found.hits]
        print(f"  {caller}: {shown}, own notes compared: {found.compared}")
        return found.hits

    print("note 3 is for ann:")
    ask("ann")
    before = ask("bob")
    index.remove(3)
    print("note 3 is gone; bob cannot tell the difference:")
    print(f"  bob: same scores: {ask('bob') == before}")
    print("note 3 is for everybody:")
    index.put(3, NOTES[3][0].split())
    ask("bob")


if __name__ == "__main__":
    main()
