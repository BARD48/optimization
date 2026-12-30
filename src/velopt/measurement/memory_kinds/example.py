"""A process that reads a large index file through a mapping, and one that really leaks."""

from __future__ import annotations

from velopt.measurement.memory_kinds import baseline, memory_kinds, parse_memory_kinds
from velopt.measurement.memory_kinds.benchmark import MIB, Usage, proc_texts


def _text(value: int | None) -> str:
    return "unknown" if value is None else f"{value / MIB:+,.0f} MiB"


def main() -> None:
    idle = Usage(heap=200, mapped=40, shared=10, swapped=0)
    later = {
        "reads a mapped index": Usage(heap=205, mapped=940, shared=10, swapped=0),
        "keeps every request": Usage(heap=1100, mapped=40, shared=10, swapped=0),
        "keeps them, partly swapped": Usage(heap=210, mapped=40, shared=10, swapped=890),
    }
    before = proc_texts(idle)
    for name, usage in later.items():
        after = proc_texts(usage)
        alarm = baseline.looks_like_a_leak(before[0], after[0], allowed=100 * MIB)
        gained = parse_memory_kinds(*after).growth_since(parse_memory_kinds(*before))
        print(f"{name}: one number says {'leak' if alarm else 'no leak'}")
        print("  " + ", ".join(f"{kind} {_text(value)}" for kind, value in gained.items()))

    start = memory_kinds()
    block = b"x" * (32 * MIB)
    gained = memory_kinds().growth_since(start)
    print(f"this process after allocating {len(block) // MIB} MiB: heap {_text(gained['heap'])}")


if __name__ == "__main__":
    main()
