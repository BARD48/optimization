"""Run a load for hours and keep what was learned, however the run ends.

A long test fails near its end more often than at its beginning, and a script that writes its
results last then has none. Here every sample is one line of JSON, written and flushed when it is
taken. The file alone is enough to see how far the run came, to judge it, and to go on with it.
"""

from __future__ import annotations

import json
import math
import os
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import accumulate
from pathlib import Path
from typing import Any, TextIO

#: Reads the figures to watch. ``None`` for one that is not known.
Sampler = Callable[[], Mapping[str, float | None]]
#: Looks at one sample's figures and returns why the run must stop, or ``None``.
StopRule = Callable[[Mapping[str, float | None]], str | None]


@dataclass(frozen=True)
class SoakPhase:
    """A stretch of the run: ``step`` is repeated for ``seconds``; without one, the phase rests."""

    name: str
    seconds: float
    step: Callable[[], object] | None = None


@dataclass(frozen=True)
class SoakSummary:
    """What a file holds. ``outcome``: ``completed``, ``stopped``, ``failed`` or ``unfinished``."""

    outcome: str
    reason: str
    seconds: float
    steps: int
    samples: tuple[dict[str, Any], ...]

    def series(self, name: str, phase: str | None = None) -> list[tuple[float, float | None]]:
        """(seconds, value) of one figure, from all phases or from the one named ``phase``."""
        return [
            (sample["at"], sample["values"].get(name))
            for sample in self.samples
            if phase is None or sample["phase"] == phase
        ]


def read_soak(path: str | os.PathLike[str]) -> SoakSummary:
    """Read a run's file, also one of a run that was cut off in the middle of a line."""
    whole, _, _ = Path(path).read_text(encoding="utf-8").rpartition("\n")
    lines = [json.loads(line) for line in whole.splitlines()]
    samples = tuple(line for line in lines if "values" in line)
    end = lines[-1] if lines and "outcome" in lines[-1] else {}
    return SoakSummary(
        outcome=end.get("outcome", "unfinished"),
        reason=end.get("reason", "" if end else "the file ends without a last word"),
        seconds=lines[-1]["at"] if lines else 0.0,
        steps=lines[-1]["steps"] if lines else 0,
        samples=samples,
    )


def _write(file: TextIO, line: Mapping[str, Any]) -> None:
    file.write(json.dumps(line) + "\n")
    file.flush()


def _drop_half_line(path: Path) -> None:
    data = path.read_bytes()
    if data and not data.endswith(b"\n"):
        with path.open("r+b") as file:
            file.truncate(data.rfind(b"\n") + 1)


def run_soak(
    phases: Sequence[SoakPhase],
    sample: Sampler,
    path: str | os.PathLike[str],
    *,
    every: float = 10.0,
    stop_rules: Iterable[StopRule] = (),
    resume: bool = False,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> SoakSummary:
    """Go through ``phases`` in order, take a sample every ``every`` seconds, return the summary.

    An existing file is never overwritten: ``FileExistsError``, unless ``resume`` is set. Then the
    run goes on where the file ends, in the phase that belongs to that time; a completed run is
    only read. An exception of a step or of the sampler is written down as the outcome and passes
    through. Samples are taken between steps, so a long step delays the next one.
    """
    if not phases or any(phase.seconds <= 0 for phase in phases):
        raise ValueError("at least one phase, each longer than zero seconds")
    if every <= 0:
        raise ValueError("every must be positive")
    path, rules = Path(path), tuple(stop_rules)
    offset, steps = 0.0, 0
    if resume and path.exists():
        _drop_half_line(path)
        before = read_soak(path)
        if before.outcome == "completed":
            return before
        offset, steps = before.seconds, before.steps
    began = clock()
    at = due = offset

    with path.open("a" if resume else "x", encoding="utf-8", newline="\n") as file:

        def take(phase: str) -> str | None:
            values = dict(sample())
            _write(file, {"at": at, "phase": phase, "steps": steps, "values": values})
            return next((why for rule in rules if (why := rule(values))), None)

        outcome, reason = "completed", ""
        try:
            for phase, end in zip(phases, accumulate(p.seconds for p in phases), strict=True):
                while not reason and (at := offset + clock() - began) < end:
                    if at >= due:
                        reason = take(phase.name) or ""
                        due += every * (math.floor((at - due) / every) + 1)
                    elif phase.step is not None:
                        phase.step()
                        steps += 1
                    else:
                        sleep(min(due, end) - at)
            if reason:
                outcome = "stopped"
            else:
                reason = take(phases[-1].name) or ""
        except BaseException as error:
            outcome, reason = "failed", f"{type(error).__name__}: {error}"
            raise
        finally:
            _write(file, {"at": at, "steps": steps, "outcome": outcome, "reason": reason})
    return read_soak(path)
