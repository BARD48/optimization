"""Tune the last stage of a pipeline on recorded outputs of the stages before it.

Trying ten settings of a ranking step by running the whole pipeline ten times costs ten times the
search in front of it, and if that search is not perfectly repeatable, its noise lands in the
comparison. Here the outputs of the early stages are recorded once, under a key made from their
content, and every variant of the late stage works on the same recording. A changed input or a
changed version of an early stage has another key, so it can never meet an old recording.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any


def _text(value: Any) -> str:
    """JSON in one fixed form, so that equal content gives equal bytes."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


class StageRecorder:
    """Keeps the outputs of pipeline stages as files in ``folder``, one for each content key.

    Record *raw* outputs, not scores: a better scorer can then be applied to old recordings. The
    counters tell what happened: ``computed`` and ``replayed`` count single outputs, ``damaged``
    counts recordings that were cut off or altered and had to be made again.

    Files appear complete or not at all, so a process that dies leaves none behind that could be
    mistaken for a recording. One recorder belongs to one thread; several processes may share a
    folder, and at worst each computes the same outputs.
    """

    def __init__(self, folder: str | os.PathLike[str]) -> None:
        self._folder = Path(folder)
        self._folder.mkdir(parents=True, exist_ok=True)
        self.computed = self.replayed = self.damaged = 0

    def path(self, stage: str, version: str, inputs: Sequence[Any]) -> Path:
        """Where the recording of this stage, version and inputs is, or would be."""
        if not stage.replace("-", "").replace("_", "").isalnum():
            raise ValueError("a stage name consists of letters, digits, '-' and '_'")
        key = hashlib.sha256(_text([stage, version, list(inputs)]).encode()).hexdigest()
        return self._folder / f"{stage}-{key[:32]}.jsonl"

    def outputs(
        self,
        stage: str,
        version: str,
        inputs: Sequence[Any],
        compute: Callable[[Any], Any],
    ) -> list[Any]:
        """``[compute(item) for item in inputs]``, computed at most once for this content.

        ``version`` stands for everything about the stage that is not in its inputs: its code, its
        settings, the model behind it. Change it when one of them changes. Inputs and outputs are
        plain JSON values; what comes back has gone through JSON in the first run too, so tuples
        are lists every time. Raises ``ValueError`` for ``nan`` and ``TypeError`` for other types.
        Nothing is recorded if ``compute`` raises.
        """
        path = self.path(stage, version, inputs)
        found = self._read(path, len(inputs))
        if found is not None:
            self.replayed += len(found)
            return found
        lines = [_text(compute(item)) for item in inputs]
        self.computed += len(lines)
        self._write(path, lines)
        return [json.loads(line) for line in lines]

    def _read(self, path: Path, count: int) -> list[Any] | None:
        try:
            content = path.read_bytes()
        except FileNotFoundError:
            return None
        body, _, seal = content.rstrip(b"\n").rpartition(b"\n")
        body = body + b"\n" if body else body
        if seal != self._seal(body, count):
            self.damaged += 1
            return None
        return [json.loads(line) for line in body.decode().split("\n")[:-1]]

    @staticmethod
    def _seal(body: bytes, count: int) -> bytes:
        digest = hashlib.sha256(body).hexdigest()
        return _text({"complete": count, "sha256": digest}).encode()

    def _write(self, path: Path, lines: list[str]) -> None:
        body = "".join(f"{line}\n" for line in lines).encode()
        partial = path.with_name(f"{path.name}.{os.getpid()}.partial")
        try:
            partial.write_bytes(body + self._seal(body, len(lines)) + b"\n")
            os.replace(partial, path)
        finally:
            partial.unlink(missing_ok=True)
