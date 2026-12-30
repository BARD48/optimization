"""Checks that every technique is registered, complete, documented and really runs."""

from __future__ import annotations

import ast
import contextlib
import importlib
import io
import re
import subprocess
import sys
from collections.abc import Iterator
from importlib.util import find_spec
from pathlib import Path

from velopt import catalog

PARTS = ("baseline", "optimized", "example", "benchmark")
HEADINGS = (
    "Problem",
    "When to use it",
    "Approach",
    "Baseline implementation",
    "Optimized implementation",
    "Usage",
    "Benchmark",
    "Time complexity",
    "Space complexity",
    "Trade-offs",
    "Limitations",
    "Tests",
)
_LINK = re.compile(r"\[[^\]]*\]\(([^)#\s]+)[^)]*\)")
_PLACEHOLDER = re.compile(r"\b(TODO|FIXME|XXX|TBD|NotImplemented yet|lorem ipsum)\b", re.IGNORECASE)


def _hollow(node: ast.AST) -> bool:
    """A function whose body is only a docstring, ``pass`` or ``...``."""
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return False
    if any(_name(d) in {"overload", "abstractmethod"} for d in node.decorator_list):
        return False
    body = [
        part
        for part in node.body
        if not (isinstance(part, ast.Expr) and isinstance(part.value, ast.Constant))
    ]
    return all(isinstance(part, ast.Pass) for part in body)


def _name(node: ast.expr) -> str:
    """``Protocol`` for ``Protocol``, ``typing.Protocol`` and ``Protocol[T]``."""
    if isinstance(node, ast.Subscript):
        node = node.value
    return node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")


def source_problems(label: str, text: str, *, standalone: bool) -> Iterator[str]:
    """What is wrong with one source file: empty, unfinished, or not usable on its own."""
    tree = ast.parse(text)
    if not any(isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) for n in ast.walk(tree)):
        yield f"{label}: holds no function"
    protocols = {
        id(item)
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef) and any(_name(b) == "Protocol" for b in node.bases)
        for item in ast.walk(node)
    }
    for node in ast.walk(tree):
        if _hollow(node) and id(node) not in protocols:
            yield f"{label}: {node.name} does nothing"  # type: ignore[attr-defined]
        if standalone:
            names = []
            if isinstance(node, ast.ImportFrom):
                names = ["." if node.level else node.module or ""]
                if names == ["velopt"] and [alias.name for alias in node.names] == ["_native"]:
                    continue  # the optional accelerator; without it the module must still work
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            for name in names:
                if name == "." or name.split(".")[0] in {"velopt", "experiments", "tests"}:
                    yield f"{label}: must stand alone but imports {name}"
    match = _PLACEHOLDER.search(text)
    if match:
        yield f"{label}: unfinished ({match.group(0)})"


def readme_problems(label: str, path: Path) -> Iterator[str]:
    if not path.is_file():
        yield f"{label}: no README.md"
        return
    text = path.read_text(encoding="utf-8")
    present = {line.lstrip("#").strip() for line in text.splitlines() if line.startswith("## ")}
    for heading in HEADINGS:
        if heading not in present:
            yield f"{label}: README has no section '{heading}'"
    if _PLACEHOLDER.search(text):
        yield f"{label}: README is unfinished"
    yield from link_problems(path)


def link_problems(path: Path) -> Iterator[str]:
    for target in _LINK.findall(path.read_text(encoding="utf-8")):
        if "://" in target or target.startswith("mailto:"):
            continue
        if not (path.parent / target).exists():
            yield f"{path.name} in {path.parent.name}: broken link {target}"


def _folder(entry: catalog.Technique) -> Path | None:
    if entry.is_experiment:
        root = catalog.checkout_root()
        return root / "experiments" / entry.domain / entry.name if root else None
    try:
        spec = find_spec(entry.module)
    except ModuleNotFoundError:  # not even its domain exists
        return None
    return Path(spec.origin).parent if spec and spec.origin else None


def _entry_problems(entry: catalog.Technique) -> Iterator[str]:
    folder = _folder(entry)
    if folder is None or not folder.is_dir():
        yield f"{entry.id}: its folder is missing"
        return
    for part in PARTS:
        file = folder / f"{part}.py"
        label = f"{entry.id}/{part}.py"
        if not file.is_file():
            yield f"{label}: missing"
            continue
        yield from source_problems(
            label, file.read_text(encoding="utf-8"), standalone=part == "optimized"
        )
    yield from readme_problems(entry.id, folder / "README.md")
    root = catalog.checkout_root()
    if root is not None:
        tests = [
            f for f in (root / entry.tests).glob("test_*.py") if "def test_" in f.read_text("utf-8")
        ]
        if not tests:
            yield f"{entry.id}: no test in {entry.tests}"


def _runs(entry: catalog.Technique, run_examples: bool) -> Iterator[str]:
    if catalog.missing_extras(entry):
        return
    try:
        suite = catalog.load_suite(entry.id)
    except Exception as error:
        yield f"{entry.id}: benchmark does not load: {type(error).__name__}: {error}"
        return
    if suite.technique != entry.id:
        yield f"{entry.id}: its benchmark says it is {suite.technique}"
    if run_examples and not entry.services:
        printed = io.StringIO()
        try:
            with contextlib.redirect_stdout(printed):
                catalog.load_part(entry, "example").main()
        except Exception as error:
            yield f"{entry.id}: the example failed: {type(error).__name__}: {error}"
            return
        if not printed.getvalue().strip():
            yield f"{entry.id}: the example shows nothing"


def _unregistered() -> Iterator[str]:
    known = {(entry.is_experiment, entry.domain, entry.name) for entry in catalog.load()}
    roots = [(False, Path(__file__).parent)]
    checkout = catalog.checkout_root()
    if checkout:
        roots.append((True, checkout / "experiments"))
    for experiment, root in roots:
        for domain in catalog.DOMAINS:
            for folder in sorted((root / domain).glob("*/")):
                if folder.name.startswith(("_", ".")):
                    continue
                if (experiment, domain, folder.name) not in known:
                    where = "experiments" if experiment else "velopt"
                    yield f"{where}/{domain}/{folder.name}: not in catalog.toml"


def _documents() -> Iterator[str]:
    root = catalog.checkout_root()
    if root is None:
        return
    from velopt.render import render_catalog

    written = root / "CATALOG.md"
    if not written.is_file() or written.read_text(encoding="utf-8") != render_catalog():
        yield "CATALOG.md is not what catalog.toml says; run: python scripts/render_catalog.py"
    for document in (*root.glob("*.md"), *(root / "docs").rglob("*.md")):
        yield from link_problems(document)


def imports_nothing_heavy() -> Iterator[str]:
    """``import velopt`` must stay free; a heavy import there would tax every technique."""
    code = "import sys, velopt; print(len([m for m in sys.modules if m.startswith('velopt.')]))"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    if done.returncode == 0 and done.stdout.strip() != "0":
        yield "import velopt loads its own modules"


def check_all(*, run_examples: bool = True, only: str | None = None) -> list[str]:
    """Every problem found, or an empty list."""
    importlib.invalidate_caches()
    entries = [catalog.find(only)] if only else list(catalog.load())
    if catalog.checkout_root() is None:
        entries = [entry for entry in entries if not entry.is_experiment]
    problems = []
    for entry in entries:
        found = list(_entry_problems(entry))
        problems += found or list(_runs(entry, run_examples))
    if not only:
        problems += [*_unregistered(), *_documents(), *imports_nothing_heavy()]
    return problems
