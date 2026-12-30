"""The exit code against the kernel's counters, on made-up groups whose fate is known."""

from __future__ import annotations

import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.measurement.kill_evidence import baseline, optimized


@dataclass(frozen=True)
class Fate:
    """What happened to a group: kills in it and below it, and how its main process ended."""

    name: str
    truth: bool
    exit_code: int
    own: int = 0
    below: int = 0
    replaced: bool = False


FATES = (
    Fate("ended well", False, 0),
    Fate("main process killed", True, -9, own=1),
    Fate("child killed, main process went on", True, 0, own=1),
    Fate("child in a group below killed", True, 1, below=2),
    Fate("SIGKILL after a deadline", False, 137),
    Fate("killed, then replaced", True, -9, own=1, replaced=True),
)


def write_group(folder: Path, *, instance: str, own: int, total: int) -> None:
    """The files of a group as the kernel shows them, and a note of which instance it is."""
    text = "low 0\nhigh 0\nmax 412\noom {0}\noom_kill {0}\noom_group_kill 0\n"
    (folder / "memory.events").write_text(text.format(total))
    (folder / "memory.events.local").write_text(text.format(own))
    (folder / "instance").write_text(instance)


def instance_of(folder: Path) -> str:
    return (folder / "instance").read_text()


@dataclass(frozen=True)
class Verdicts:
    killed: tuple[bool | None, ...]
    fates: tuple[Fate, ...]


def _by_exit_code(prepared: tuple[Path, Sequence[Fate]]) -> Verdicts:
    fates = prepared[1]
    answers = (baseline.killed_for_memory(fate.exit_code) for fate in fates)
    return Verdicts(tuple(answers), tuple(fates))


def judge(folder: Path, fate: Fate) -> optimized.KillVerdict:
    """Live through a fate: counters that are not at zero, the evidence, the event, a verdict."""
    write_group(folder, instance="first", own=3, total=5)
    evidence = optimized.KillEvidence(folder, identity=instance_of)
    if fate.replaced:
        write_group(folder, instance="second", own=0, total=0)
    elif fate.own or fate.below:
        write_group(folder, instance="first", own=3 + fate.own, total=5 + fate.own + fate.below)
    return evidence.verdict(fate.exit_code)


def _by_counters(prepared: tuple[Path, Sequence[Fate]]) -> Verdicts:
    folder, fates = prepared
    return Verdicts(tuple(judge(folder, fate).killed for fate in fates), tuple(fates))


def _folder(fates: Sequence[Fate]) -> tuple[Path, Sequence[Fate]]:
    return Path(tempfile.mkdtemp(prefix="kill-evidence-")), fates


def _remove(prepared: tuple[Path, Sequence[Fate]]) -> None:
    for file in prepared[0].iterdir():
        file.unlink()
    prepared[0].rmdir()


def right_when_simple(expected: Verdicts, result: Verdicts) -> bool:
    """Where the exit code is enough, both must give the true answer."""
    simple = {"ended well", "main process killed"}
    return expected.fates == result.fates and all(
        first == second == fate.truth
        for first, second, fate in zip(expected.killed, result.killed, expected.fates, strict=True)
        if fate.name in simple
    )


def _facts(verdicts: Verdicts) -> Mapping[str, float]:
    pairs = list(zip(verdicts.killed, verdicts.fates, strict=True))
    return {
        "wrong": sum(killed is not None and killed != fate.truth for killed, fate in pairs),
        "unknown": sum(killed is None for killed, _ in pairs),
        "of": len(pairs),
    }


SUITE = Suite(
    technique="measurement.kill_evidence",
    variants=(
        Variant("exit code", _by_exit_code, setup=_folder, teardown=_remove),
        Variant("kernel's counters", _by_counters, setup=_folder, teardown=_remove),
    ),
    datasets={
        "small": lambda: FATES,
        "medium": lambda: FATES * 5,
        "large": lambda: FATES * 25,
    },
    equivalent=right_when_simple,
    observe=_facts,
    time_is_secondary=True,
    notes="wrong: groups for which 'killed for lack of memory' was answered wrongly; the files are "
    "made up, and most of the time goes into writing them",
)
