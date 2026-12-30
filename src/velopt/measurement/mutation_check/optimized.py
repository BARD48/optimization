"""Test a test: plant a fault in the code, run the test, and see whether it complains.

A comparison of old and new that is given only sorted input, or that swallows its own error, passes
for every implementation. That looks exactly like a good result. So the code is changed in one
place at a time, ``<`` into ``<=`` or 1 into 2, and the test must fail each time. The changes are
made in memory, and each one is tried in a process of its own, with a limit of time.

This file is also the program of that process.
"""

from __future__ import annotations

import ast
import importlib
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Collection, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from importlib.abc import Loader, MetaPathFinder
from pathlib import Path
from types import ModuleType
from typing import Any

_OPERATORS: dict[type[ast.AST], type[ast.AST]] = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.FloorDiv,
    ast.FloorDiv: ast.Mult,
    ast.Div: ast.Mult,
    ast.Mod: ast.FloorDiv,
    ast.Pow: ast.Mult,
    ast.LShift: ast.RShift,
    ast.RShift: ast.LShift,
    ast.BitAnd: ast.BitOr,
    ast.BitOr: ast.BitAnd,
    ast.BitXor: ast.BitOr,
    ast.And: ast.Or,
    ast.Or: ast.And,
    ast.USub: ast.UAdd,
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
}
_NEVER_IMPORTED = 3
#: Parents that say more about a changed number than the number alone.
_CONTEXT = (ast.expr, ast.keyword, ast.Return, ast.Assign, ast.AnnAssign, ast.AugAssign)


class CheckFails(RuntimeError):
    """The check does not pass on the unchanged code, so it can tell nothing about changes."""


@dataclass(frozen=True)
class Mutant:
    """One planted fault, for example ``clamp: x < low -> x <= low``.

    The name does not contain the line, so that it stays the same when lines move.
    """

    name: str
    line: int

    def __str__(self) -> str:
        return f"line {self.line}, {self.name}"


@dataclass(frozen=True)
class MutationReport:
    """``survived``: the check passed although the code was wrong. All in the order of the source.

    A fault that made the check run into its limit of time is not in ``caught`` but apart, because
    a machine that is merely busy gives the same picture.
    """

    survived: tuple[Mutant, ...]
    caught: tuple[Mutant, ...]
    timed_out: tuple[Mutant, ...]


class _Change:
    """Exchanges one thing in the tree. Doing it twice restores the tree."""

    def __init__(self, shown: ast.AST, line: int, holder: Any, place: str | int, new: Any) -> None:
        self.shown, self.line = shown, line
        self._holder, self._place, self._new = holder, place, new

    def swap(self) -> None:
        if isinstance(self._place, int):
            old = self._holder[self._place]
            self._holder[self._place] = self._new
        else:
            old = getattr(self._holder, self._place)
            setattr(self._holder, self._place, self._new)
        self._new = old


def _changes(node: ast.AST, parent: ast.AST | None, scope: str) -> Iterator[tuple[str, _Change]]:
    """All changes below ``node``, in the order of the source, with the function they are in."""
    line = getattr(node, "lineno", 0)
    if isinstance(node, ast.BinOp | ast.AugAssign | ast.BoolOp | ast.UnaryOp):
        swapped = _OPERATORS.get(type(node.op))
        if swapped:
            yield scope, _Change(node, line, node, "op", swapped())
        elif isinstance(node.op, ast.Not):  # "not not x" is x as true or false
            twice = ast.UnaryOp(ast.Not(), node.operand)  # type: ignore[union-attr]
            yield scope, _Change(node, line, node, "operand", twice)
    elif isinstance(node, ast.Compare):
        for place, operator in enumerate(node.ops):
            yield scope, _Change(node, line, node.ops, place, _OPERATORS[type(operator)]())
    elif isinstance(node, ast.Constant) and isinstance(node.value, bool | int | float):
        value = not node.value if isinstance(node.value, bool) else node.value + 1
        shown = parent if isinstance(parent, _CONTEXT) else node
        yield scope, _Change(shown, line, node, "value", value)
    inner = scope
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        inner = node.name if scope == "<module>" else f"{scope}.{node.name}"
    for field, value in ast.iter_fields(node):
        if field in ("annotation", "returns", "type_params"):
            continue
        for child in value if isinstance(value, list) else [value]:
            if isinstance(child, ast.AST) and not _is_guard(child):
                yield from _changes(child, node, inner)


def _is_guard(node: ast.AST) -> bool:
    """``if __name__ == "__main__"`` and ``if TYPE_CHECKING`` do not run under a test."""
    return isinstance(node, ast.If) and any(
        getattr(part, "id", getattr(part, "attr", "")) in ("__name__", "TYPE_CHECKING")
        for part in ast.walk(node.test)
    )


def _mutants(tree: ast.Module, functions: Collection[str] | None) -> list[tuple[Mutant, str]]:
    """The planted faults, each with the source text of the whole module that has it."""
    seen: Counter[str] = Counter()
    found, unknown = [], set(functions or ())
    for scope, change in list(_changes(tree, None, "<module>")):
        if functions is not None:
            wanted = {name for name in functions if scope == name or scope.startswith(f"{name}.")}
            unknown -= wanted
            if not wanted:
                continue
        before = ast.unparse(change.shown)
        change.swap()
        name = f"{scope}: {before} -> {ast.unparse(change.shown)}"
        text = ast.unparse(tree)
        change.swap()
        seen[name] += 1
        if seen[name] > 1:
            name += f" #{seen[name]}"
        found.append((Mutant(name, change.line), text))
    if unknown:
        raise ValueError(f"nothing to change in {', '.join(sorted(unknown))}")
    return found


def _source_file(module: str, search: list[str]) -> Path:
    """Where the source of a module is, without importing it."""
    # Python remembers what is in a folder, and may not have seen a file written a moment ago.
    importlib.invalidate_caches()
    places: Any = search
    spec, name = None, ""
    for part in module.split("."):
        name = f"{name}.{part}" if name else part
        spec = importlib.machinery.PathFinder.find_spec(name, places)
        if spec is None:
            raise ValueError(f"module {module} cannot be found")
        places = spec.submodule_search_locations or []
    if spec is None or not spec.origin or not spec.origin.endswith(".py"):
        raise ValueError(f"module {module} has no Python source")
    return Path(spec.origin)


def survivors(
    module: str,
    check: str,
    *,
    path: Sequence[str | os.PathLike[str]] = (),
    functions: Collection[str] | None = None,
    exclude: Collection[str] = (),
    timeout: float = 10.0,
    workers: int = 1,
    max_mutants: int = 500,
) -> MutationReport:
    """Run ``check`` against ``module`` once for every planted fault, and report who survived.

    ``module`` is an importable name. ``check`` is ``"module:function"``: a function without
    arguments that imports the module under test and raises, or returns ``False``, if it is wrong.
    ``path`` is searched before ``sys.path``. ``functions`` limits the faults to some functions,
    methods or classes. ``exclude`` holds the names of mutants that behave like the original, and
    so cannot be caught; a name that does not exist is an error.

    The source file is only read. Every check runs in a new process that is ended after
    ``timeout`` seconds, ``workers`` of them at a time. Raises :class:`CheckFails` if the check
    does not pass on the unchanged code, and ``ValueError`` for wrong arguments.
    """
    if not timeout > 0 or workers < 1 or max_mutants < 1:
        raise ValueError("timeout, workers and max_mutants must be above 0")
    if not all(check.partition(":")):
        raise ValueError(f"check must look like 'module:function', not {check!r}")
    search = [*map(str, path), *sys.path]
    file = _source_file(module, search)
    tree = ast.parse(importlib.util.decode_source(file.read_bytes()))
    mutants = _mutants(tree, functions)
    misspelt = set(exclude) - {mutant.name for mutant, _ in mutants}
    if misspelt:
        raise ValueError(f"no such mutant: {', '.join(sorted(misspelt))}")
    mutants = [(mutant, text) for mutant, text in mutants if mutant.name not in exclude]
    if not mutants:
        raise ValueError(f"there is nothing to change in {module}")
    if len(mutants) > max_mutants:
        raise ValueError(f"{len(mutants)} mutants, max_mutants is {max_mutants}; name functions")

    job = {"path": search, "module": module, "file": str(file), "check": check}
    _require_a_working_check(job, ast.unparse(tree), timeout)

    def outcome(text: str) -> int | None:
        return _run(job, text, timeout)[0]

    pool = ThreadPoolExecutor(workers)
    try:
        codes = list(pool.map(outcome, [text for _, text in mutants]))
    finally:
        pool.shutdown(cancel_futures=True)
    pairs = [(mutant, code) for (mutant, _), code in zip(mutants, codes, strict=True)]
    return MutationReport(
        survived=tuple(mutant for mutant, code in pairs if code == 0),
        caught=tuple(mutant for mutant, code in pairs if code not in (0, None)),
        timed_out=tuple(mutant for mutant, code in pairs if code is None),
    )


def _require_a_working_check(job: dict[str, Any], text: str, timeout: float) -> None:
    code, errors = _run(job, text, timeout)
    if code == _NEVER_IMPORTED:
        raise CheckFails(f"{job['check']} never imports {job['module']}")
    if code != 0:
        reason = f"takes longer than {timeout:g} s" if code is None else "fails"
        failure = CheckFails(f"{job['check']} {reason} on the unchanged code")
        if errors:
            failure.add_note(errors)
        raise failure


def _run(job: dict[str, Any], text: str, timeout: float) -> tuple[int | None, str]:
    """Exit code (``None``: ended after ``timeout``) and the end of the error output."""
    command = [sys.executable, "-P", os.path.abspath(__file__)]
    try:
        done = subprocess.run(
            command,
            input=json.dumps({**job, "source": text}).encode(),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None, ""
    return done.returncode, done.stderr.decode(errors="replace")[-4000:].strip()


# From here on: the process that tries one mutant.


class _InPlaceOfTheFile(MetaPathFinder, Loader):
    """Answers the import of one module with the changed source."""

    def __init__(self, module: str, file: str, source: str) -> None:
        self._module, self._file, self._source = module, file, source
        self.used = False

    def find_spec(
        self, name: str, path: Any = None, target: ModuleType | None = None
    ) -> importlib.machinery.ModuleSpec | None:
        if name != self._module:
            return None
        places = [os.path.dirname(self._file)] if self._file.endswith("__init__.py") else None
        return importlib.util.spec_from_file_location(
            name, self._file, loader=self, submodule_search_locations=places
        )

    def exec_module(self, module: ModuleType) -> None:
        self.used = True
        exec(compile(self._source, self._file, "exec"), module.__dict__)


def _child() -> int:
    job = json.load(sys.stdin.buffer)
    sys.path[:] = job["path"]
    finder = _InPlaceOfTheFile(job["module"], job["file"], job["source"])
    sys.meta_path.insert(0, finder)
    module, _, name = job["check"].partition(":")
    check: Any = importlib.import_module(module)
    for part in name.split("."):
        check = getattr(check, part)
    wrong = check() is False
    return _NEVER_IMPORTED if not finder.used else int(wrong)


if __name__ == "__main__":
    raise SystemExit(_child())
