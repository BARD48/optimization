"""Process only what changed since the last run, and stay right when a run fails or is cut off."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from hashlib import blake2b
from pathlib import Path


@dataclass
class RunReport:
    """What one run found and did. ``failed`` maps a key to the exception that stopped it."""

    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unchanged: int = 0
    failed: dict[str, Exception] = field(default_factory=dict)
    full: bool = False  #: there was no usable manifest, so everything was processed


class Manifest:
    """Remembers a digest of every input that was processed successfully, in the file ``path``.

    ``version`` names the processor and its settings. Another version makes every input count as
    changed. One run at a time may use a manifest; there is no lock between threads or processes.
    """

    def __init__(self, path: str | os.PathLike[str], version: str) -> None:
        self._path = Path(path)
        name = version.encode()
        self._start = blake2b(len(name).to_bytes(8, "little") + name, digest_size=16)
        # The value None marks an input in doubt: work on it was begun and did not succeed.
        self._known: dict[str, str | None] | None = self._read()

    def _digest(self, content: bytes) -> str:
        digest = self._start.copy()
        digest.update(content)
        return digest.hexdigest()

    def _read(self) -> dict[str, str | None] | None:
        try:
            checksum, _, body = self._path.read_bytes().partition(b"\n")
        except FileNotFoundError:
            return None
        if checksum != blake2b(body).hexdigest().encode():
            return None
        known: dict[str, str | None] = json.loads(body)
        return known

    def _save(self, known: dict[str, str | None]) -> None:
        body = json.dumps(known, separators=(",", ":")).encode()
        beside = self._path.with_name(self._path.name + ".new")
        try:
            with open(beside, "wb") as file:
                file.write(blake2b(body).hexdigest().encode() + b"\n" + body)
                file.flush()
                os.fsync(file.fileno())
            os.replace(beside, self._path)
        except BaseException:
            beside.unlink(missing_ok=True)
            raise

    def run(
        self,
        inputs: Mapping[str, bytes],
        process: Callable[[str, bytes], object],
        discard: Callable[[str], object],
        clear: Callable[[], object],
    ) -> RunReport:
        """Bring the output up to date with ``inputs`` and return what was done.

        ``process(key, content)`` is called for new and changed inputs, ``discard(key)`` for
        inputs that are gone. ``clear()`` is called first when there is no usable manifest,
        because leftovers in the output cannot be known then. All three must be safe to repeat:
        after a crash the same call is made again. ``inputs`` may read lazily, for example from
        files; a content is then read once to compare it and once more to process it.

        An exception from ``process`` or ``discard`` is reported, the others go on, and the next
        run tries that input again. Anything that is not an ``Exception``, such as a keyboard
        interrupt, ends the run; what was finished until then is remembered.
        """
        report = RunReport(full=self._known is None)
        if self._known is None:
            clear()
        known = dict(self._known or {})
        for key, content in inputs.items():
            if key not in known:
                report.added.append(key)
            elif known[key] != self._digest(content):
                report.changed.append(key)
            else:
                report.unchanged += 1
        report.removed = [key for key in known if key not in inputs]

        touched = [*report.added, *report.changed, *report.removed]
        if touched or self._known is None:
            # Written before anything is touched: a crash then leaves doubt, not false certainty.
            known.update(dict.fromkeys(touched))
            self._save(known)
            self._known = known
        if touched:
            try:
                self._work(report, known, inputs, process, discard)
            finally:
                self._save(known)
        return report

    def _work(
        self,
        report: RunReport,
        known: dict[str, str | None],
        inputs: Mapping[str, bytes],
        process: Callable[[str, bytes], object],
        discard: Callable[[str], object],
    ) -> None:
        for key in report.removed:
            try:
                discard(key)
            except Exception as error:
                report.failed[key] = error
            else:
                del known[key]
        for key in (*report.added, *report.changed):
            try:
                content = inputs[key]
                process(key, content)
            except Exception as error:
                report.failed[key] = error
            else:
                known[key] = self._digest(content)
