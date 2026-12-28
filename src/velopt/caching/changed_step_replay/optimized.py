"""Run only those steps of a pipeline that a change can reach.

The output of a step depends on its code and its inputs, and on nothing else if the step is written
so. Outputs are kept under a digest of both. After a change the next run finds the outputs of all
steps before it, and also of steps after it whose inputs turn out to be the same as before.
"""

from __future__ import annotations

import hashlib
import marshal
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from graphlib import TopologicalSorter
from typing import Any, NamedTuple


@dataclass(frozen=True)
class Step:
    """``run`` gets the values named by ``needs``, in this order, and returns the output.

    ``needs`` names other steps or inputs of the pipeline. ``version`` stands for the code of
    ``run`` and everything it uses besides its arguments: change it when one of them changes.
    """

    name: str
    run: Callable[..., Any]
    needs: tuple[str, ...] = ()
    version: str = "1"


class StepRun(NamedTuple):
    """The outputs of all steps by name, and the names of the steps that really ran."""

    outputs: dict[str, Any]
    executed: tuple[str, ...]


def plain_digest(value: Any) -> bytes:
    """A digest of text, bytes, numbers, ``None`` and lists, tuples and dictionaries of them.

    Raises :class:`TypeError` for other objects. Dictionaries whose names are in another order have
    another digest, which costs a run of the next step and is never wrong.
    """
    try:
        return hashlib.sha256(marshal.dumps(value, 2)).digest()
    except ValueError as error:
        raise TypeError(f"no digest of a {type(value).__name__}: {error}") from None


class StepRunner:
    """Keeps the last ``max_outputs`` outputs of steps, over any number of runs and pipelines.

    A step must depend only on its arguments and its version, and must not change its arguments.
    ``digest(value)`` identifies an input or an output that other steps need; pass your own for
    arrays and other types. Thread-safe; steps run in the calling thread, one after the other.
    """

    def __init__(
        self, *, digest: Callable[[Any], bytes] = plain_digest, max_outputs: int = 256
    ) -> None:
        if max_outputs < 1:
            raise ValueError("max_outputs must be at least 1")
        self._digest = digest
        self._max_outputs = max_outputs
        self._lock = threading.Lock()
        self._kept: OrderedDict[bytes, Any] = OrderedDict()

    def run(self, steps: Iterable[Step], inputs: Mapping[str, Any]) -> StepRun:
        """All outputs, as if every step had run.

        If a step raises, its exception reaches the caller with a note that names the step. The
        outputs of the steps before it are kept, so the next run continues there. Raises
        :class:`ValueError` for a name that is used twice, a need that nobody provides, or a circle.
        """
        plan = _plan(steps, inputs)
        values, digests = dict(inputs), {}
        executed = []
        for step in plan:
            identity = hashlib.sha256(repr((step.name, step.version)).encode())
            for name in step.needs:
                if name not in digests:
                    digests[name] = self._digest(values[name])
                identity.update(hashlib.sha256(digests[name]).digest())  # of one length each
            key = identity.digest()
            with self._lock:
                found = key in self._kept
                if found:
                    self._kept.move_to_end(key)
                    values[step.name] = self._kept[key]
            if found:
                continue
            try:
                output = step.run(*(values[name] for name in step.needs))
            except Exception as error:
                error.add_note(f"in step {step.name!r}")
                raise
            executed.append(step.name)
            values[step.name] = output
            with self._lock:
                self._kept[key] = output
                self._kept.move_to_end(key)
                if len(self._kept) > self._max_outputs:
                    self._kept.popitem(last=False)
        return StepRun({step.name: values[step.name] for step in plan}, tuple(executed))


def _plan(steps: Iterable[Step], inputs: Mapping[str, Any]) -> list[Step]:
    """The steps in an order in which each comes after what it needs."""
    by_name: dict[str, Step] = {}
    for step in steps:
        if step.name in by_name or step.name in inputs:
            raise ValueError(f"the name {step.name!r} is used twice")
        by_name[step.name] = step
    for step in by_name.values():
        for name in step.needs:
            if name not in by_name and name not in inputs:
                raise ValueError(f"step {step.name!r} needs {name!r}, which nobody provides")
    graph = {step.name: [n for n in step.needs if n in by_name] for step in by_name.values()}
    return [by_name[name] for name in TopologicalSorter(graph).static_order()]
