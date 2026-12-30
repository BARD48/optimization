"""A day of a machine: idle, overloaded, and two situations in which its use is misleading."""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass

from velopt.bench import Suite, Variant
from velopt.concurrency.pressure_signal import baseline, optimized
from velopt.concurrency.pressure_signal.optimized import parse_pressure

EVERY, PHASE = 2.0, 60.0
#: use of the processor, share of time in which something waits, seconds in the queue, overloaded?
SITUATIONS = {
    "idle": (0.2, 0.0, 0.0, False),
    "overloaded": (0.99, 0.7, 2.0, True),
    "busy, nobody waits": (0.97, 0.03, 0.0, False),
    "all wait for the disk": (0.3, 0.6, 1.0, True),
}


@dataclass(frozen=True)
class Tick:
    now: float
    situation: str
    settled: bool
    use: float
    pressure_file: str
    waits: list[float]


@dataclass(frozen=True)
class Outcome:
    #: The verdicts in the two clear situations, once they have lasted for a while.
    clear: list[bool]
    false_alarms: int
    missed: int
    reactions: int


def _day(phases: int) -> list[Tick]:
    pick, average, now = random.Random(phases), 0.0, 0.0
    ticks: list[Tick] = []
    names = list(SITUATIONS)
    for number in range(phases):
        name = names[(number * 3) % 4]
        use, stalled, wait, _ = SITUATIONS[name]
        end = now + PHASE
        while now < end:
            now += EVERY
            average += (100 * stalled - average) * (1 - math.exp(-EVERY / 10))
            line = f"avg10={average:.2f} avg60=0.00 avg300=0.00 total={int(now * 1e6)}"
            waits = [wait + pick.uniform(0, 0.01) for _ in range(4)]
            if pick.random() < 0.2:
                waits.append(0.5)  # a burst: one entry waits, the others do not
            settled = end - now < PHASE / 2
            ticks.append(Tick(now, name, settled, use, f"some {line}\nfull {line}\n", waits))
    return ticks


def _watch(
    make: Callable[[Callable[[], Tick]], baseline.UseThreshold | optimized.WaitPressure],
) -> Callable[[list[Tick]], Outcome]:
    def run(ticks: list[Tick]) -> Outcome:
        tick = ticks[0]
        signal = make(lambda: tick)
        clear: list[bool] = []
        false_alarms = missed = reactions = 0
        for tick in ticks:  # the signal reads it through the function above
            for wait in tick.waits:
                signal.waited(wait)
            reading = signal.check()
            reactions += reading.react
            if tick.settled:
                pressed, overloaded = bool(reading.pressed), SITUATIONS[tick.situation][3]
                false_alarms += pressed and not overloaded
                missed += overloaded and not pressed
                if tick.situation in ("idle", "overloaded"):
                    clear.append(pressed)
        return Outcome(clear, false_alarms, missed, reactions)

    return run


def _by_waiting(tick: Callable[[], Tick]) -> optimized.WaitPressure:
    return optimized.WaitPressure(
        resources=("io",),
        read=lambda _: parse_pressure(tick().pressure_file)["some"].last_10,
        clock=lambda: tick().now,
    )


SUITE = Suite(
    technique="concurrency.pressure_signal",
    variants=(
        Variant("use above 85 %", _watch(lambda tick: baseline.UseThreshold(lambda: tick().use))),
        Variant("time spent waiting", _watch(_by_waiting)),
    ),
    datasets={"small": lambda: _day(16), "medium": lambda: _day(100), "large": lambda: _day(600)},
    equivalent=lambda expected, result: expected.clear == result.clear,
    observe=lambda outcome: {
        "false_alarms": outcome.false_alarms,
        "missed": outcome.missed,
        "reactions": outcome.reactions,
    },
    time_is_secondary=True,
    notes="a look every 2 s of a simulated day; both must agree when the machine is clearly idle "
    "or clearly overloaded",
)
