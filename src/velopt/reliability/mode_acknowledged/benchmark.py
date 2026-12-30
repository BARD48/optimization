"""A change that must wait until nobody writes in the old mode, in simulated seconds."""

from __future__ import annotations

import random
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.mode_acknowledged import baseline, optimized

LOOKS_EVERY = 20  # ticks between two looks at the wanted mode; one tick is 0.1 s


@dataclass(frozen=True)
class Outcome:
    final: list[str]
    writes_before: int
    writes_after: int
    waited: float


@dataclass
class Process:
    #: Look at the wanted mode, change if needed, and return the mode that is served.
    look: Callable[[], str]
    phase: int
    #: Ticks that it needs for its old work before it can change.
    finishing: int
    serving: str = "write"
    left: int | None = None


class World:
    """Processes that look at the mode in turns and write one row in each tick."""

    def __init__(self) -> None:
        self.tick = 0
        self.processes: list[Process] = []
        self.done = False
        self.writes = [0, 0]

    def clock(self) -> float:
        return self.tick / 10

    def step(self, _: float = 0) -> None:
        self.tick += 1
        for process in self.processes:
            if (self.tick + process.phase) % LOOKS_EVERY == 0 or process.left is not None:
                wanted = process.look()
                if wanted != process.serving:
                    process.left = process.finishing if process.left is None else process.left - 1
                    if process.left <= 0:
                        process.serving, process.left = wanted, None
                        process.look()
            self.writes[self.done] += process.serving == "write"


def _processes(world: World, count: int, look_for: Callable[[Process], Callable[[], str]]) -> None:
    pick = random.Random(count)
    for _ in range(count):
        process = Process(str, pick.randrange(LOOKS_EVERY), pick.randint(0, 30))
        process.look = look_for(process)
        world.processes.append(process)


def _finish(world: World, waited: float) -> Outcome:
    world.done = True
    for _ in range(100):
        world.step()
    before, after = world.writes
    return Outcome([process.serving for process in world.processes], before, after, waited)


def _flag(count: int) -> Outcome:
    with tempfile.TemporaryDirectory(prefix="velopt-") as folder:
        world, flag = World(), baseline.ModeFlag(Path(folder, "mode"), default="write")
        _processes(world, count, lambda process: flag.wanted)
        for _ in range(50):
            world.step()
        flag.ask("read")
        return _finish(world, 0.0)


def _acknowledged(count: int) -> Outcome:
    world = World()
    switch = optimized.ModeSwitch(":memory:", default="write", lifetime=10, clock=world.clock)

    def look_for(process: Process) -> Callable[[], str]:
        member = switch.join("process")
        return lambda: member.serve(process.serving)

    _processes(world, count, look_for)
    for _ in range(50):
        world.step()
    revision, start = switch.ask("read"), world.clock()
    switch.wait(revision, timeout=60, sleep=world.step)
    outcome = _finish(world, world.clock() - start)
    switch.close()
    return outcome


SUITE = Suite(
    technique="reliability.mode_acknowledged",
    variants=(Variant("flag", _flag), Variant("flag and answers", _acknowledged)),
    datasets={"small": lambda: 4, "medium": lambda: 20, "large": lambda: 80},
    equivalent=lambda expected, result: expected.final == result.final,
    observe=lambda outcome: {
        "old_mode_writes_after_done": outcome.writes_after,
        "waited_s": round(outcome.waited, 1),
    },
    time_is_secondary=True,
    notes="seconds are simulated; in the end all processes have to be in the new mode",
)
