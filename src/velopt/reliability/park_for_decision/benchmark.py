"""Many runs that each need an answer: what is held while the answers are outstanding."""

from __future__ import annotations

import asyncio
import tempfile
from dataclasses import dataclass
from pathlib import Path

from velopt.bench import Suite, Variant
from velopt.reliability.park_for_decision import Action, DecisionStore
from velopt.reliability.park_for_decision.baseline import WaitInRequest

_CONTEXT = 64 * 1024  # stands for what a waiting request keeps in memory


@dataclass(frozen=True)
class Outcome:
    results: list[int]
    peak_held: int


class _Held:
    """Counts the request contexts that exist at the same time."""

    def __init__(self) -> None:
        self.now = self.peak = 0

    def hold(self) -> bytearray:
        self.now += 1
        self.peak = max(self.peak, self.now)
        return bytearray(_CONTEXT)

    def release(self, context: bytearray) -> None:
        self.now -= 1


ACTIONS = {"double": Action(lambda number: 2 * number, "double-v1")}


def _waiting(runs: int) -> Outcome:
    async def work() -> Outcome:
        held = _Held()
        desk = WaitInRequest(ACTIONS, places=runs, hold=held.hold, release=held.release)
        asked: list[str] = []
        tasks = [
            asyncio.create_task(
                desk.run("double", number, deciders={"ana"}, ttl=60, ask=asked.append)
            )
            for number in range(runs)
        ]
        while len(asked) < runs:
            await asyncio.sleep(0)
        for key in asked:
            desk.decide(key, by="ana", approve=True)
        return Outcome(await asyncio.gather(*tasks), held.peak)

    return asyncio.run(work())


def _parked(runs: int) -> Outcome:
    held = _Held()
    with (
        tempfile.TemporaryDirectory() as folder,
        DecisionStore(Path(folder) / "d.db", ACTIONS) as store,
    ):
        shown = []
        for number in range(runs):
            context = held.hold()
            shown.append(store.park("double", number, deciders={"ana"}, ttl=60))
            held.release(context)
        results = [
            store.decide(view.id, by="ana", approve=True, digest=view.digest).result
            for view in shown
        ]
    return Outcome(results, held.peak)


SUITE = Suite(
    technique="reliability.park_for_decision",
    variants=(Variant("wait inside the request", _waiting), Variant("park", _parked)),
    datasets={"small": lambda: 3, "medium": lambda: 10, "large": lambda: 40},
    equivalent=lambda expected, result: expected.results == result.results,
    observe=lambda outcome: {"peak_contexts_held": outcome.peak_held},
    time_is_secondary=True,
    notes="parking writes to the disk, so it is slower; the point is what is held meanwhile",
)
