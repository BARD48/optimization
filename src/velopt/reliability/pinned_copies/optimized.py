"""Pins all definitions of one rule, so that none of them can change unnoticed.

A fast path often repeats a rule that is defined elsewhere: a limit in SQL and in Python, a filter
in a query and in a cache. A test with examples shows that both are equal today, for these examples.
Here the text of every definition has a fingerprint in a file next to the code. Any change fails a
check until somebody has looked at all of them and stored the new fingerprints.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast


@dataclass(frozen=True)
class Definition:
    """Where a rule, or a copy of it, is written down.

    ``path`` is relative to the root of the pin. In a Python file, ``name`` is a function, a class
    or a variable, with dots for what is inside of a class: ``"Limits.largest"``. In other files,
    ``between`` holds a text in the first and a text in the last line of the passage. Without either
    the whole file counts.
    """

    path: str
    name: str | None = None
    between: tuple[str, str] | None = None

    def __post_init__(self) -> None:
        if self.name is not None and self.between is not None:
            raise ValueError("give a name or two texts to look between, not both")
        if self.between is not None and not all(self.between):
            raise ValueError("the texts to look between must not be empty")

    @property
    def label(self) -> str:
        return (
            self.path
            + (f"::{self.name}" if self.name else "")
            + (f"::{self.between[0]}" if self.between else "")
        )


class RuleChanged(AssertionError):
    """Definitions of a rule are not what was reviewed. The labels say which."""

    def __init__(
        self, rule: str, changed: Sequence[str], missing: Sequence[str], unreviewed: Sequence[str]
    ) -> None:
        self.rule = rule
        self.changed, self.missing = tuple(changed), tuple(missing)
        self.unreviewed = tuple(unreviewed)
        found = (("changed", changed), ("missing", missing), ("not reviewed yet", unreviewed))
        lines = [f"  {what}: {', '.join(labels)}" for what, labels in found if labels]
        advice = "Compare all of its definitions, then store their fingerprints with review()."
        super().__init__("\n".join([f"the rule {rule!r} is not as reviewed.", *lines, advice]))


class RulePin:
    """One rule with all of its definitions, and their fingerprints in the JSON file ``store``.

    ``store`` belongs into version control, next to the code; one file can hold many rules. Call
    :meth:`check` from a test, and :meth:`review` by hand. Reading is safe from several threads and
    processes; two reviews at the same time are not.
    """

    def __init__(
        self,
        rule: str,
        definitions: Iterable[Definition],
        *,
        store: str | os.PathLike[str],
        root: str | os.PathLike[str] = ".",
    ) -> None:
        self.rule = rule
        self._definitions = tuple(definitions)
        self._store, self._root = Path(store), Path(root)
        labels = [definition.label for definition in self._definitions]
        if len(labels) < 2 or len(set(labels)) != len(labels):
            raise ValueError("a rule needs at least two different definitions to compare")

    def check(self) -> None:
        """Raise :class:`RuleChanged` unless every definition is there and as it was reviewed.

        The layout and the comments of Python code do not count, nor do docstrings. In other files
        blank lines and the spaces around and between words do not count. A file that cannot be read
        or parsed is a missing definition.
        """
        entry = self._stored().get(self.rule, {})
        reviewed = cast("dict[str, str]", entry.get("definitions", {}))
        present = self._fingerprints()
        missing = [label for label, print_ in present.items() if print_ is None]
        missing += [label for label in reviewed if label not in present]
        unreviewed = [label for label in present if label not in reviewed and label not in missing]
        changed = [
            label
            for label, print_ in present.items()
            if print_ is not None and label in reviewed and reviewed[label] != print_
        ]
        if missing or unreviewed or changed:
            raise RuleChanged(self.rule, changed, missing, unreviewed)

    def review(self, note: str) -> None:
        """Store the present fingerprints: somebody has compared all definitions.

        ``note`` says who or why, for the next reader. Raises :class:`RuleChanged` and stores
        nothing if a definition is missing.
        """
        if not note.strip():
            raise ValueError("say in a note why the definitions agree")
        present = self._fingerprints()
        missing = [label for label, print_ in present.items() if print_ is None]
        if missing:
            raise RuleChanged(self.rule, [], missing, [])
        pins = self._stored()
        pins[self.rule] = {"definitions": present, "note": note}
        text = json.dumps(pins, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        temporary = self._store.with_name(self._store.name + ".new")
        temporary.write_text(text, encoding="utf-8", newline="\n")
        os.replace(temporary, self._store)

    def _stored(self) -> dict[str, dict[str, object]]:
        try:
            text = self._store.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        pins: dict[str, dict[str, object]] = json.loads(text)
        return pins

    def _fingerprints(self) -> dict[str, str | None]:
        return {each.label: _fingerprint(self._root, each) for each in self._definitions}


def _fingerprint(root: Path, definition: Definition) -> str | None:
    """``None`` if the definition is not there."""
    try:
        text = (root / definition.path).read_text(encoding="utf-8")
        if definition.name is not None:
            found = list(_named(ast.parse(text), definition.name.split(".")))
            content = "\n".join(map(_shape, found))
        elif definition.between is not None:
            content = _normal_lines(_passage(text, *definition.between))
        elif definition.path.endswith(".py"):
            content = _shape(ast.parse(text))
        else:
            content = _normal_lines(text)
    except (OSError, ValueError, SyntaxError):  # ValueError: not UTF-8, or a null byte
        return None
    return hashlib.sha256(content.encode()).hexdigest()[:32] if content else None


def _named(scope: ast.AST, path: list[str]) -> Iterator[ast.AST]:
    """Every definition of a name in a module or class, also in branches of ``if`` and ``try``."""
    first, *rest = path
    for node in ast.iter_child_nodes(scope):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            if node.name != first:
                continue
            if not rest:
                yield node
            elif isinstance(node, ast.ClassDef):
                yield from _named(node, rest)
        elif isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = {n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name)}
            if not rest and first in names:
                yield node
        elif isinstance(node, ast.stmt | ast.ExceptHandler):
            yield from _named(node, path)


def _shape(node: object) -> str:
    """The syntax tree as text, without positions, docstrings and empty fields.

    Unlike ``ast.dump`` it leaves out what is empty, so that a field added by a later version of
    Python changes nothing.
    """
    if isinstance(node, list):
        return "[" + ",".join(map(_shape, node)) + "]"
    if not isinstance(node, ast.AST):
        return f"{type(node).__name__}:{node!a}"
    parts = []
    for name, value in ast.iter_fields(node):
        if name == "body" and isinstance(value, list) and _has_docstring(node):
            value = value[1:]
        if value is None and isinstance(node, ast.Constant) and name == "value":
            parts.append("value=None")
        elif value is not None and value != [] and name not in ("kind", "type_comment", "ctx"):
            parts.append(f"{name}={_shape(value)}")
    return f"{type(node).__name__}({','.join(parts)})"


def _has_docstring(node: ast.AST) -> bool:
    documented = ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
    return isinstance(node, documented) and ast.get_docstring(node, clean=False) is not None


def _passage(text: str, first: str, last: str) -> str:
    """The lines from the one with ``first`` to the next one with ``last``, or nothing."""
    lines = text.splitlines()
    start = next((n for n, line in enumerate(lines) if first in line), None)
    if start is None:
        return ""
    end = next((n for n in range(start, len(lines)) if last in lines[n]), None)
    return "" if end is None else "\n".join(lines[start : end + 1])


def _normal_lines(text: str) -> str:
    return "\n".join(words for line in text.splitlines() if (words := " ".join(line.split())))
