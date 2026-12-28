"""Leak verdicts from one number against verdicts by kind, for processes with a known history."""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass, replace

from velopt.bench import Suite, Variant
from velopt.measurement.memory_kinds import baseline, optimized

MIB = 1 << 20
ALLOWED = 64 * MIB
Texts = tuple[str, str]


@dataclass(frozen=True)
class Usage:
    """What a made-up process holds, in MiB."""

    heap: int
    mapped: int
    shared: int
    swapped: int


@dataclass(frozen=True)
class Watched:
    """The files of one process at two moments, and what happened in between."""

    before: Texts
    after: Texts
    story: str


@dataclass(frozen=True)
class Verdicts:
    stories: tuple[str, ...]
    leaking: tuple[bool, ...]


def proc_texts(usage: Usage) -> Texts:
    """The ``status`` and ``smaps_rollup`` texts of a process with this usage."""
    heap, mapped, shared, swapped = (
        size * 1024 for size in (usage.heap, usage.mapped, usage.shared, usage.swapped)
    )
    resident = heap + mapped + shared
    status = (
        f"Name:\tworker\nState:\tS (sleeping)\nPid:\t4242\nVmPeak:\t{resident * 3:>8} kB\n"
        f"VmHWM:\t{resident:>8} kB\nVmRSS:\t{resident:>8} kB\nRssAnon:\t{heap:>8} kB\n"
        f"RssFile:\t{mapped:>8} kB\nRssShmem:\t{shared:>8} kB\nVmSwap:\t{swapped:>8} kB\n"
        "Threads:\t9\nvoluntary_ctxt_switches:\t150\n"
    )
    rollup = (
        "55d0c0a00000-7ffd5a1f0000 ---p 00000000 00:00 0                  [rollup]\n"
        f"Rss:            {resident:>8} kB\nPss:            {resident:>8} kB\n"
        f"Pss_Anon:       {heap:>8} kB\nPss_File:       {mapped:>8} kB\n"
        f"Pss_Shmem:      {shared:>8} kB\nSwap:           {swapped:>8} kB\n"
        f"SwapPss:        {swapped:>8} kB\nLocked:                0 kB\n"
    )
    return status, rollup


def watched_processes(count: int, seed: int = 11) -> list[Watched]:
    """Processes that map files, share memory, stay as they are, leak, or leak into swap."""
    rng = random.Random(seed)
    processes = []
    for number in range(count):
        start = Usage(rng.randint(80, 400), rng.randint(10, 90), rng.randint(0, 20), 0)
        size = rng.randint(150, 900)
        end, story = {
            0: (replace(start, mapped=start.mapped + size), "maps files"),
            1: (replace(start, shared=start.shared + size), "shares memory"),
            2: (replace(start, heap=start.heap + rng.randint(0, 20)), "steady"),
            3: (replace(start, heap=start.heap + size), "leaks"),
            4: (replace(start, swapped=size), "leaks into swap"),
        }[number % 5]
        processes.append(Watched(proc_texts(start), proc_texts(end), story))
    return processes


def _one_number(processes: list[Watched]) -> Verdicts:
    leaking = [baseline.looks_like_a_leak(p.before[0], p.after[0], ALLOWED) for p in processes]
    return Verdicts(tuple(process.story for process in processes), tuple(leaking))


def _by_kind(processes: list[Watched]) -> Verdicts:
    leaking = []
    for process in processes:
        after = optimized.parse_memory_kinds(*process.after)
        gained = after.growth_since(optimized.parse_memory_kinds(*process.before))
        leaking.append((gained["heap"] or 0) + (gained["swapped"] or 0) > ALLOWED)
    return Verdicts(tuple(process.story for process in processes), tuple(leaking))


def finds_plain_leaks(expected: Verdicts, result: Verdicts) -> bool:
    """Both must judge the same processes and agree on steady ones and on leaks that stay in RAM."""
    return expected.stories == result.stories and all(
        verdicts.leaking[number] is (story == "leaks")
        for verdicts in (expected, result)
        for number, story in enumerate(verdicts.stories)
        if story in ("leaks", "steady")
    )


def _mistakes(verdicts: Verdicts) -> Mapping[str, float]:
    pairs = list(zip(verdicts.stories, verdicts.leaking, strict=True))
    return {
        "false_alarms": sum(alarm and not story.startswith("leaks") for story, alarm in pairs),
        "missed": sum(story.startswith("leaks") and not alarm for story, alarm in pairs),
    }


SUITE = Suite(
    technique="measurement.memory_kinds",
    variants=(Variant("one resident number", _one_number), Variant("by kind", _by_kind)),
    datasets={
        "small": lambda: watched_processes(100),
        "medium": lambda: watched_processes(1_000),
        "large": lambda: watched_processes(10_000),
    },
    equivalent=finds_plain_leaks,
    observe=_mistakes,
    time_is_secondary=True,
    notes="false_alarms: growth of mapped files or shared memory called a leak; "
    "missed: leaks that went to swap",
)
