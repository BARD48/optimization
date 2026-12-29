"""Let the number of costly patterns fall, and never grow.

A rule of zero cannot be switched on in a system with hundreds of instances, and without a rule the
number grows while others reduce it. A baseline file under version control holds what there is
today. More fails and says what is new. Less passes and asks for the baseline to be lowered. An
instance is known by its text, not by its place, so moving code is not adding any. And a count that
did not take place never counts as zero.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

_EXCERPT = 100


@dataclass(frozen=True)
class Tally:
    """What one count saw: how many files, and each instance as ``(place, text)``."""

    files: int
    found: Sequence[tuple[str, str]]


Counters = Mapping[str, Callable[[], Tally]]


@dataclass(frozen=True)
class Allowed:
    """One instance that is accepted on purpose, until the end of the day ``until``."""

    pattern: str
    text: str
    reason: str
    until: date

    def __post_init__(self) -> None:
        if not self.reason.strip():
            raise ValueError("an exception needs a reason")


@dataclass(frozen=True)
class NewInstance:
    """``more`` instances of this text than the baseline has; ``places`` are all that have it."""

    pattern: str
    text: str
    more: int
    places: tuple[str, ...]


@dataclass(frozen=True)
class RatchetReport:
    """``fallen`` maps a pattern to its count before and now.

    ``problems`` say why nothing may be concluded; ``notes`` are about exceptions and do not fail.
    """

    new: tuple[NewInstance, ...]
    fallen: Mapping[str, tuple[int, int]]
    counts: Mapping[str, int]
    problems: tuple[str, ...]
    notes: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.new and not self.problems

    @property
    def exit_code(self) -> int:
        """0 passed, 1 something new, 3 the count or the baseline is not to be trusted."""
        return 3 if self.problems else 1 if self.new else 0


def line_counter(
    files: Callable[[], Iterable[tuple[str, str]]], pattern: str, *, sample: str
) -> Callable[[], Tally]:
    """A counter of the matches of ``pattern`` in the lines of ``files`` (``(name, content)``).

    ``sample`` is a line that must match. If it does not, the counter raises ``RuntimeError``: a
    pattern that was broken would otherwise find nothing and look like success.
    """
    expression = re.compile(pattern)

    def count() -> Tally:
        if not expression.search(sample):
            raise RuntimeError(f"the pattern {pattern!r} does not match its sample")
        seen, found = 0, []
        for name, content in files():
            seen += 1
            for number, line in enumerate(content.splitlines(), 1):
                found += [(f"{name}:{number}", line)] * sum(1 for _ in expression.finditer(line))
        return Tally(seen, found)

    return count


def _normal(text: str) -> str:
    return " ".join(text.split())


def _fingerprint(text: str) -> str:
    return hashlib.sha256(_normal(text).encode("utf-8", "surrogatepass")).hexdigest()[:20]


Entry = tuple[int, dict[str, tuple[int, str]]]  # files seen; fingerprint -> count, excerpt


def _read(path: Path) -> dict[str, Entry]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data["version"] != 1:
        raise ValueError(f"unknown version {data['version']!r}")
    result: dict[str, Entry] = {}
    for name, entry in data["patterns"].items():
        instances = {key: (int(n), str(text)) for key, (n, text) in entry["instances"].items()}
        if any(count < 1 for count, _ in instances.values()):
            raise ValueError("a count below 1")
        result[name] = (int(entry["files"]), instances)
    return result


def _write(path: Path, patterns: Mapping[str, Entry]) -> None:
    """One instance per line, sorted, so that two branches that remove different ones merge."""
    blocks = []
    for name, (files, instances) in sorted(patterns.items()):
        lines = ",\n".join(
            f"    {json.dumps(key)}: {json.dumps([count, text])}"
            for key, (count, text) in sorted(instances.items())
        )
        body = f"{{\n{lines}\n   }}" if lines else "{}"
        blocks.append(
            f'  {json.dumps(name)}: {{\n   "files": {files},\n   "instances": {body}\n  }}'
        )
    text = '{\n "version": 1,\n "patterns": {\n' + ",\n".join(blocks) + "\n }\n}\n"
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _examine(
    counters: Counters,
    baseline: dict[str, Entry],
    allowed: Sequence[Allowed],
    today: date,
    cleared: Collection[str],
    retired: Collection[str],
    min_files_share: float,
    updating: bool,
) -> tuple[RatchetReport, dict[str, Entry]]:
    problems: list[str] = [] if counters else ["no counters were given"]
    notes: list[str] = []
    new: list[NewInstance] = []
    fallen: dict[str, tuple[int, int]] = {}
    counts: dict[str, int] = {}
    after: dict[str, Entry] = {}
    for name in sorted(set(baseline) - set(counters) - set(retired)):
        problems.append(f"{name}: in the baseline, but its counter did not run")
        after[name] = baseline[name]
    for exception in allowed:
        if exception.until < today:
            notes.append(f"{exception.pattern}: an exception expired: {exception.reason}")
        elif exception.pattern not in counters:
            notes.append(f"{exception.pattern}: an exception for a pattern that is not counted")
    for name, counter in counters.items():
        try:
            tally = counter()
        except Exception as error:
            problems.append(f"{name}: the counter failed: {type(error).__name__}: {error}")
            continue
        files, before = baseline.get(name, (0, {}))
        total = sum(count for count, _ in before.values())
        if name not in baseline and not updating:
            problems.append(f"{name}: it has no baseline yet")
            continue
        if tally.files < 1:
            problems.append(f"{name}: the counter saw no files")
            continue
        if tally.files < files * min_files_share:
            problems.append(f"{name}: {tally.files} files were seen, {files} at the baseline")
            continue
        if total and not tally.found and name not in cleared:
            problems.append(
                f"{name}: nothing matched where {total} did; if they are all gone, say so to the"
                " update"
            )
            continue
        places: dict[str, list[str]] = {}
        texts: dict[str, str] = {}
        for place, text in tally.found:
            key = _fingerprint(text)
            places.setdefault(key, []).append(place)
            texts[key] = _normal(text)
        current = {key: len(where) for key, where in places.items()}
        for exception in allowed:
            key = _fingerprint(exception.text)
            if exception.pattern != name or exception.until < today:
                continue
            if current.get(key, 0):
                current[key] -= 1
            else:
                notes.append(f"{name}: an exception matches nothing: {exception.reason}")
        current = {key: count for key, count in current.items() if count}
        counts[name] = sum(current.values())
        after[name] = (tally.files, {k: (n, texts[k][:_EXCERPT]) for k, n in current.items()})
        if name not in baseline:
            continue
        for key, count in current.items():
            more = count - before.get(key, (0, ""))[0]
            if more > 0:
                new.append(NewInstance(name, texts[key], more, tuple(places[key])))
        if counts[name] < total:
            fallen[name] = (total, counts[name])
    report = RatchetReport(tuple(new), fallen, counts, tuple(problems), tuple(notes))
    return report, after


def check_ratchet(
    counters: Counters,
    baseline: str | os.PathLike[str],
    *,
    allowed: Sequence[Allowed] = (),
    today: date | None = None,
    min_files_share: float = 0.5,
) -> RatchetReport:
    """Count and compare with the baseline file. Writes nothing.

    A missing or unreadable baseline, a counter that raises, sees no files or far fewer than
    before, matches nothing where it used to, or has no counterpart are all ``problems``.
    Errors of counters are reported, not raised.
    """
    today = today or date.today()
    try:
        known = _read(Path(baseline))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        problem = f"the baseline cannot be read: {type(error).__name__}: {error}"
        return RatchetReport((), {}, {}, (problem,), ())
    return _examine(counters, known, allowed, today, (), (), min_files_share, False)[0]


def update_ratchet(
    counters: Counters,
    baseline: str | os.PathLike[str],
    *,
    allowed: Sequence[Allowed] = (),
    today: date | None = None,
    cleared: Collection[str] = (),
    retired: Collection[str] = (),
    min_files_share: float = 0.5,
) -> RatchetReport:
    """Lower the baseline to what there is now, or create it. Never raises a count.

    The file is replaced in one step, and only if the report ``passed``. ``cleared`` names patterns
    whose last instance is really gone; ``retired`` patterns that are no longer counted. A pattern
    that the file does not have yet is added. ``OSError`` if the file cannot be written; an
    unreadable file is reported and left alone. Not safe against two updates at once.
    """
    today = today or date.today()
    path = Path(baseline)
    try:
        known = _read(path) if path.exists() else {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        problem = f"the baseline cannot be read: {type(error).__name__}: {error}"
        return RatchetReport((), {}, {}, (problem,), ())
    report, after = _examine(
        counters, known, allowed, today, cleared, retired, min_files_share, True
    )
    if report.passed:
        _write(path, after)
    return report
