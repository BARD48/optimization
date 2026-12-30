"""Two objects, asked with a process for each and read directly; then what changes between."""

from __future__ import annotations

from velopt.measurement.direct_counters import CounterFiles, counter_rates
from velopt.measurement.direct_counters.baseline import by_process
from velopt.measurement.direct_counters.benchmark import WANTED, CounterFolder, same_counters


def main() -> None:
    folder = CounterFolder(2)
    reader = CounterFiles(folder.root, WANTED)
    asked, read = by_process(folder.root, WANTED), reader.sample()
    print(f"two objects, wanted: {', '.join(WANTED)}")
    print(f"a process for each: {asked.seconds * 1000:7.1f} ms")
    print(f"files in one pass:  {read.seconds * 1000:7.1f} ms, {read.files} files")
    print(f"same counters: {same_counters(asked, read)}")

    first = folder.root / "group-0000" / "memory.current"
    first.write_text("77", encoding="utf-8")  # half-written: no end of line
    (folder.root / "group-0001" / "cpu.stat").write_text("usage_usec 5\n", encoding="utf-8")
    (folder.root / "group-0002").mkdir()
    (folder.root / "group-0002" / "cpu.stat").write_text("usage_usec 9\n", encoding="utf-8")
    later = reader.sample()
    print("\nthen one file is half-written, one counter starts anew, one object is new")
    print(f"unknown: {sorted(later.unknown)}")
    for name, rates in counter_rates(read, later).items():
        growth = rates["cpu.stat:usage_usec"]
        print(f"{name}: usage", "unknown" if growth is None else f"grows by {growth:.0f} a second")
    folder.remove()


if __name__ == "__main__":
    main()
