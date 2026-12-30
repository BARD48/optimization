"""A load after which part of the results is never forgotten."""

from __future__ import annotations

from velopt.measurement.retained_memory import MemoryAnatomy, explain_retained, memory_anatomy


def show(name: str, anatomy: MemoryAnatomy) -> None:
    def mib(size: int | None) -> str:
        return "not readable here" if size is None else f"{size / 2**20:.1f} MiB"

    print(
        f"{name:7} resident {mib(anatomy.resident)}, live objects {mib(anatomy.live_python)}, "
        f"{anatomy.blocks} blocks, free in the allocator: {mib(anatomy.allocator_free)}"
    )


def main() -> None:
    answers: list[bytes] = []
    cold = memory_anatomy()
    answers.extend(bytes(100_000) for _ in range(500))
    loaded = memory_anatomy()
    del answers[200:]  # the rest stays in a list that nobody clears
    idle = memory_anatomy()
    for name, anatomy in (("cold", cold), ("loaded", loaded), ("idle", idle)):
        show(name, anatomy)
    verdict = explain_retained(cold, loaded, idle)
    print(f"with the forgotten list: {verdict.kind}: {verdict.reason}")

    answers.clear()
    verdict = explain_retained(cold, loaded, memory_anatomy())
    print(f"after clearing it:       {verdict.kind}: {verdict.reason}")


if __name__ == "__main__":
    main()
