"""Two containers that both show 95 % of their limit."""

from __future__ import annotations

from velopt.measurement.reclaimable_memory import split_group_memory

MIB = 1 << 20


def _stat(**mebibytes: int) -> str:
    return "".join(f"{name} {value * MIB}\n" for name, value in mebibytes.items())


def main() -> None:
    limit = 1000 * MIB
    groups = {
        "reads many files": _stat(
            anon=250, file=660, shmem=20, kernel=30, sock=10, file_dirty=5, file_writeback=0
        ),
        "holds many objects": _stat(
            anon=640, file=270, shmem=240, kernel=30, sock=10, file_dirty=0, file_writeback=0
        ),
    }
    for name, stat in groups.items():
        memory = split_group_memory(stat, str(950 * MIB))
        assert memory.total is not None and memory.needed is not None
        assert memory.droppable is not None and memory.shared is not None
        print(f"{name}: {memory.total / limit:.0%} of the limit in use")
        print(f"  can be dropped at once: {memory.droppable // MIB:4} MiB")
        print(f"  shared memory, stays:   {memory.shared // MIB:4} MiB")
        print(f"  really needed:          {memory.needed // MIB:4} MiB")


if __name__ == "__main__":
    main()
