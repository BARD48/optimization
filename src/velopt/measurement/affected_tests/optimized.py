"""Which tests can a change reach? Read the imports, turn the graph round.

Nothing of the project is imported or run: the files are only parsed. Where the text does not say
what is loaded, the answer is "more tests", never "fewer". A selection is for the quick feedback
after a change. It does not replace the full run, which stays necessary at fixed times and before
every release.
"""

from __future__ import annotations

import ast
import os
from collections import deque
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

SKIPPED_FOLDERS = frozenset({"__pycache__", "node_modules"})
SKIPPED_AT_TOP = frozenset({"venv", "build", "dist"})  # deeper down these are package names

# Calls that load code which the text of the file does not name.
_OPAQUE_CALLS = frozenset(
    {
        "exec",
        "eval",
        "run_path",
        "spec_from_file_location",
        "iter_modules",
        "walk_packages",
        "entry_points",
    }
)
# Calls whose first argument names a module.
_NAMING_CALLS = frozenset({"import_module", "__import__", "run_module", "importorskip"})
# Calls that may get a dotted name of something to replace, which imports its module.
_PATCHING_CALLS = frozenset({"patch", "setattr", "delattr"})


@dataclass(frozen=True)
class ImportGraph:
    """``imports`` maps every file that was read to the files that loading it may load.

    ``unknown`` maps a file whose imports cannot be told from its text to the reason. Plain data:
    it can be stored (for example as JSON) and built again with the two mappings.
    """

    imports: Mapping[str, tuple[str, ...]]
    unknown: Mapping[str, str]


@dataclass(frozen=True)
class SelectionRule:
    """A changed path that matches ``pattern`` needs the tests that match one of ``tests``.

    Both are ``fnmatch`` patterns on whole paths, so ``*`` also matches ``/``. No test patterns
    means that no test can see such a file.
    """

    pattern: str
    tests: tuple[str, ...] = ()


@dataclass(frozen=True)
class AffectedSelection:
    """``reasons`` names, for every selected test, why it is selected.

    ``everything`` says that nothing could be left out; ``why`` then says why. Otherwise ``why``
    counts the selection.
    """

    tests: tuple[str, ...]
    reasons: Mapping[str, str]
    everything: bool
    why: str


def is_test_file(path: str) -> bool:
    """The default names of pytest: ``test_*.py`` and ``*_test.py``."""
    name = path.rsplit("/", 1)[-1]
    return name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))


def _plain(path: str) -> str:
    return path.replace("\\", "/").removeprefix("./")


def python_sources(root: Path | str) -> dict[str, bytes]:
    """All ``.py`` files below ``root``, keyed by their path from it with ``/``.

    Hidden folders, caches, virtual environments and, at the top only, ``build``, ``dist`` and
    ``venv`` are left out. Links to folders are not followed. ``OSError`` if a folder or a file
    cannot be read: a missing file would be a missing edge.
    """

    def fail(error: OSError) -> None:
        raise error

    top = Path(root)
    if not top.is_dir():
        raise NotADirectoryError(str(top))
    found: dict[str, bytes] = {}
    for folder, folders, files in os.walk(top, onerror=fail):
        folders[:] = sorted(
            name
            for name in folders
            if not name.startswith(".")
            and name not in SKIPPED_FOLDERS
            and not (Path(folder) == top and name in SKIPPED_AT_TOP)
            and not (Path(folder) / name / "pyvenv.cfg").is_file()
        )
        for name in sorted(files):
            if name.endswith(".py"):
                path = Path(folder) / name
                found[path.relative_to(top).as_posix()] = path.read_bytes()
    return found


def _ancestors(path: str) -> list[str]:
    """The folders above a file, the root ``""`` first."""
    parts = path.split("/")[:-1]
    return ["/".join(parts[:end]) for end in range(len(parts) + 1)]


def _join(folder: str, name: str) -> str:
    return f"{folder}/{name}" if folder else name


class _Resolver:
    def __init__(self, files: Collection[str]) -> None:
        self.files = files

    def along(self, folder: str, parts: Sequence[str]) -> list[str]:
        """Every file that importing ``parts`` from ``folder`` would execute."""
        found = []
        for part in parts:
            folder = _join(folder, part)
            found += [c for c in (f"{folder}.py", f"{folder}/__init__.py") if c in self.files]
        return found

    def submodules(self, folder: str, parts: Sequence[str]) -> list[str]:
        """The direct modules of a package, for ``from package import *``."""
        for part in parts:
            folder = _join(folder, part)
        prefix = f"{folder}/" if folder else ""
        found = []
        for path in self.files:
            if path.startswith(prefix):
                rest = path.removeprefix(prefix).split("/")
                if len(rest) == 1 or (len(rest) == 2 and rest[1] == "__init__.py"):
                    found.append(path)
        return found


class _Reader:
    """The edges of one file."""

    def __init__(self, path: str, resolver: _Resolver, roots: Sequence[str]) -> None:
        self.path = path
        self.resolver = resolver
        self.folder = path.rpartition("/")[0]
        # A name can be found from a source root, or from a folder above the file, which test
        # runners and scripts put on the search path. All that fit count.
        self.bases = dict.fromkeys([*roots, *_ancestors(path)])
        self.edges: set[str] = set()
        self.unknown = ""

    def mark(self, node: ast.AST, what: str) -> None:
        if not self.unknown:
            self.unknown = f"{what} in line {getattr(node, 'lineno', 0)}"

    def absolute(self, name: str, imported: Sequence[str] = ()) -> None:
        parts = name.split(".")
        for base in self.bases:
            self.add(base, parts, imported)

    def relative(self, level: int, name: str, imported: Sequence[str]) -> None:
        above = self.folder.split("/") if self.folder else []
        if level - 1 > len(above):
            return  # beyond the top: the import fails when it runs
        base = "/".join(above[: len(above) - (level - 1)])
        parts = name.split(".") if name else []
        if not parts:
            own = _join(base, "__init__.py")
            if own in self.resolver.files:
                self.edges.add(own)
        self.add(base, parts, imported)

    def add(self, base: str, parts: Sequence[str], imported: Sequence[str]) -> None:
        self.edges.update(self.resolver.along(base, parts))
        for item in imported:
            if item == "*":
                self.edges.update(self.resolver.submodules(base, parts))
            else:
                # A module of that name, or only an attribute of the package: both are kept.
                self.edges.update(self.resolver.along(base, [*parts, item]))

    def dotted(self, name: str, node: ast.AST, package: ast.expr | None) -> None:
        """A module name given as a string."""
        if not name.startswith("."):
            self.absolute(name)
        elif isinstance(package, ast.Name) and package.id in ("__name__", "__package__"):
            rest = name.lstrip(".")
            self.relative(len(name) - len(rest), rest, ())
        else:
            self.mark(node, "a relative name with a computed package")

    def read(self, tree: ast.Module) -> None:
        aliases: dict[str, str] = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name in _NAMING_CALLS | _OPAQUE_CALLS:
                        aliases[alias.asname or alias.name] = alias.name
                    if node.module == "sys" and alias.name in ("path", "*"):
                        self.mark(node, "the search path is used")
        called: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.absolute(alias.name)
            elif isinstance(node, ast.ImportFrom):
                names = [alias.name for alias in node.names]
                if node.level:
                    self.relative(node.level, node.module or "", names)
                elif node.module:
                    self.absolute(node.module, names)
            elif isinstance(node, ast.Call):
                called.add(id(node.func))
                self.call(node, aliases)
            elif isinstance(node, ast.Assign):
                self.plugins(node, node.targets, node.value)
            elif isinstance(node, ast.AnnAssign | ast.AugAssign) and node.value is not None:
                self.plugins(node, [node.target], node.value)
        for node in ast.walk(tree):
            # ``load = importlib.import_module`` hides where it is called.
            if isinstance(node, ast.Name | ast.Attribute) and id(node) not in called:
                name = _last_name(node)
                if name in ("import_module", "__import__") or aliases.get(name) in _NAMING_CALLS:
                    self.mark(node, f"{name} passed on")
                if _is_sys_path(node):
                    self.mark(node, "the search path is used")

    def call(self, node: ast.Call, aliases: Mapping[str, str]) -> None:
        name = _last_name(node.func)
        name = aliases.get(name, name)
        # ``eval`` and ``exec`` are the builtins only as bare names; ``model.eval()`` is not.
        if name in _OPAQUE_CALLS and (
            name not in ("eval", "exec") or isinstance(node.func, ast.Name)
        ):
            self.mark(node, f"{name}()")
            return
        keywords = {word.arg: word.value for word in node.keywords}
        first = node.args[0] if node.args else keywords.get("name")
        text = first.value if isinstance(first, ast.Constant) else None
        if name in _NAMING_CALLS:
            if not isinstance(text, str):
                self.mark(node, f"{name}() of a computed name")
                return
            second = node.args[1] if len(node.args) > 1 else keywords.get("package")
            self.dotted(text, node, second)
            if name == "__import__" and (len(node.args) > 1 or keywords):
                self.mark(node, "__import__() with more arguments")
        elif name in _PATCHING_CALLS and isinstance(text, str) and "." in text:
            self.absolute(text)

    def plugins(self, node: ast.stmt, targets: Sequence[ast.expr], value: ast.expr) -> None:
        if not any(isinstance(t, ast.Name) and t.id == "pytest_plugins" for t in targets):
            return
        items = value.elts if isinstance(value, ast.List | ast.Tuple) else [value]
        for item in items:
            if isinstance(item, ast.Constant) and isinstance(item.value, str):
                self.absolute(item.value)
            else:
                self.mark(node, "computed pytest_plugins")


def _last_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else ""


def _is_sys_path(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "path"
        and isinstance(node.value, ast.Name)
        and node.value.id == "sys"
    )


def build_import_graph(
    sources: Mapping[str, str | bytes], *, roots: Sequence[str] = ("", "src")
) -> ImportGraph:
    """Parse ``sources`` (path to content) and return who may load whom.

    ``roots`` are the folders, from the top of the project, from which absolute imports start.
    Besides its imports, a file depends on every ``__init__.py`` above it, and a test file on every
    ``conftest.py`` above it. A file that cannot be parsed is marked as unknown.
    """
    contents = {_plain(path): text for path, text in sources.items()}
    resolver = _Resolver(contents.keys())
    starts = [_plain(root).strip("/").removeprefix(".") for root in roots]
    imports: dict[str, tuple[str, ...]] = {}
    unknown: dict[str, str] = {}
    for path, text in contents.items():
        reader = _Reader(path, resolver, starts)
        try:
            reader.read(ast.parse(text))
        except (SyntaxError, ValueError, RecursionError) as error:
            reader.unknown = f"cannot be parsed ({type(error).__name__})"
        beside = ["__init__.py"]
        if is_test_file(path):
            beside.append("conftest.py")
        for folder in _ancestors(path):
            reader.edges.update(
                c for name in beside if (c := _join(folder, name)) in resolver.files
            )
        reader.edges.discard(path)
        imports[path] = tuple(sorted(reader.edges))
        if reader.unknown:
            unknown[path] = reader.unknown
    return ImportGraph(imports, unknown)


def _reach(users: Mapping[str, Collection[str]], starts: Iterable[str]) -> dict[str, str | None]:
    """Everything that reaches a start, each with its next step on a shortest way there."""
    towards: dict[str, str | None] = dict.fromkeys(sorted(starts))
    waiting = deque(towards)
    while waiting:
        used = waiting.popleft()
        for user in sorted(users.get(used, ())):
            if user not in towards:
                towards[user] = used
                waiting.append(user)
    return towards


def _way(towards: Mapping[str, str | None], start: str) -> Iterator[str]:
    step: str | None = start
    while step is not None:
        yield step
        step = towards[step]


def affected_tests(
    changed: Iterable[str] | None,
    graph: ImportGraph,
    *,
    before: ImportGraph | None = None,
    rules: Sequence[SelectionRule] = (),
    always: Collection[str] = (),
    is_test: Callable[[str], bool] = is_test_file,
) -> AffectedSelection:
    """The test files of ``graph`` that a change of ``changed`` can reach.

    ``changed`` holds added, changed and deleted paths, for a renamed file both names, from the
    same top as the graph. ``graph`` is the state after the change, ``before`` the state before it;
    with ``before``, both sets of edges count and files that are in only one of them count as
    changed. ``always`` are patterns of tests that are selected every time, for example those that
    start the program as a new process.

    Also selected every time: tests that reach a file with unknown imports. All tests are selected
    if ``changed`` is ``None``, if a changed path is neither a file of a graph nor covered by a
    rule, or if a rule names tests that do not exist. The function keeps no state.
    """
    tests = sorted(path for path in graph.imports if is_test(path))

    def everything(why: str) -> AffectedSelection:
        return AffectedSelection(tuple(tests), dict.fromkeys(tests, why), True, why)

    if changed is None:
        return everything("it is not known what changed")
    paths = {_plain(path) for path in changed}
    old: Mapping[str, tuple[str, ...]] = before.imports if before else {}
    if before is not None:
        paths |= graph.imports.keys() ^ old.keys()

    reasons: dict[str, str] = {}
    starts = []
    for path in sorted(paths):
        matching = [rule for rule in rules if fnmatchcase(path, rule.pattern)]
        for rule in matching:
            for pattern in rule.tests:
                named = [test for test in tests if fnmatchcase(test, pattern)]
                if not named:
                    return everything(f"the rule {rule.pattern!r} names no test with {pattern!r}")
                for test in named:
                    reasons.setdefault(test, f"rule {rule.pattern!r} for {path}")
        if path in graph.imports or path in old:
            if before is None and path not in graph.imports:
                return everything(f"{path} is gone and there is no graph from before")
            starts.append(path)
        elif not matching:
            kind = "was not read" if path.endswith(".py") else "is not Python"
            return everything(f"{path} {kind} and no rule covers it")

    users: dict[str, set[str]] = {}
    for edges in (graph.imports, old):
        for user, used in edges.items():
            for path in used:
                users.setdefault(path, set()).add(user)
    towards = _reach(users, starts)
    unknown = {**(before.unknown if before else {}), **graph.unknown}
    blind = _reach(users, unknown)
    for test in tests:
        if test in towards:
            way = list(_way(towards, test))
            reasons[test] = "changed" if len(way) == 1 else "imports " + " -> ".join(way[1:])
        elif test in blind:
            way = list(_way(blind, test))
            reasons.setdefault(test, f"always: {way[-1]} has {unknown[way[-1]]}")
        elif any(fnmatchcase(test, pattern) for pattern in always):
            reasons.setdefault(test, "always: named by the caller")
    chosen = tuple(test for test in tests if test in reasons)
    return AffectedSelection(chosen, reasons, False, f"{len(chosen)} of {len(tests)} test files")
