"""The same summary of a table, computed inside the service and in a limited child."""

from __future__ import annotations

import inspect
import random
import sys

from velopt.bench import Suite, Variant
from velopt.reliability.limited_child import ChildOutcome, run_limited
from velopt.reliability.limited_child.baseline import run_in_process


def summarise(data: bytes) -> bytes:
    """The job. It keeps the whole table as objects, as parsers do."""
    rows = [line.split(",") for line in data.decode().splitlines()]
    totals: dict[str, int] = {}
    for name, amount in rows:
        totals[name] = totals.get(name, 0) + int(amount)
    return "\n".join(f"{name},{totals[name]}" for name in sorted(totals)).encode()


def _table(rows: int) -> bytes:
    pick = random.Random(rows)
    return "\n".join(
        f"item-{pick.randrange(100)},{pick.randrange(9999)}" for _ in range(rows)
    ).encode()


PROGRAM = (
    "from __future__ import annotations\nimport sys\n"
    + inspect.getsource(summarise)
    + "\nsys.stdout.buffer.write(summarise(sys.stdin.buffer.read()))\n"
)


def _in_child(data: bytes) -> bytes:
    result = run_limited(
        [sys.executable, "-I", "-S", "-c", PROGRAM],
        stdin=data,
        seconds=60,
        memory=None if sys.platform == "darwin" else 1024**3,
    )
    if result.outcome is not ChildOutcome.OK:
        raise RuntimeError(f"{result.outcome}: {result.stderr.decode(errors='replace')}")
    return result.stdout


SUITE = Suite(
    technique="reliability.limited_child",
    variants=(
        Variant("in the service", lambda data: run_in_process(summarise, data)),
        Variant("limited child", _in_child),
    ),
    datasets={
        "small": lambda: _table(1_000),
        "medium": lambda: _table(30_000),
        "large": lambda: _table(120_000),
    },
    notes="protection costs the start of a process; python peak is the memory of the service only",
)
