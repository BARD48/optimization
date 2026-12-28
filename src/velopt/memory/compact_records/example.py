"""Hold the same records as objects and as bytes, and compare what they weigh."""

from __future__ import annotations

from velopt.bench.data import records
from velopt.memory._held import held_bytes
from velopt.memory.compact_records import CompactRecords, RecordError


def main() -> None:
    rows = [{**row, "tags": ["a", "b"], "parent": None} for row in records(2000)]
    compact = CompactRecords(rows)
    print(f"as objects: {held_bytes(rows):>9,} bytes")
    print(f"as bytes:   {held_bytes(compact):>9,} bytes")
    print("same content:", list(compact) == rows)

    copy = compact[7]
    copy["name"] = "changed"
    print("changing a copy changes the container:", compact[7]["name"] == "changed")
    try:
        CompactRecords([{"ok": 1}, {"callback": lambda: None}])
    except RecordError as error:
        print("refused:", str(error).split(":")[0])


if __name__ == "__main__":
    main()
