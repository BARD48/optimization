"""List every container that lives as long as the process, and demand a reason for each.

A dictionary at module level is shared by every request, tenant and user. The review that would
notice it looks at changes, not at everything, and one forgotten cache is enough. This check reads
the source with ``ast``, lists the containers, and fails for any that is neither bound to a scope
nor listed with a written reason. A new one therefore fails until somebody has thought about it.
"""

from __future__ import annotations

import ast
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

_BUILDERS = frozenset(
    {
        "list",
        "dict",
        "set",
        "bytearray",
        "deque",
        "defaultdict",
        "OrderedDict",
        "Counter",
        "ChainMap",
        "WeakValueDictionary",
        "WeakKeyDictionary",
        "WeakSet",
        "Queue",
        "LifoQueue",
        "PriorityQueue",
        "SimpleQueue",
    }
)
_DISPLAYS = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)
_MEMOS = frozenset({"cache", "lru_cache"})
_MUTATORS = frozenset(
    {
        "add",
        "append",
        "appendleft",
        "clear",
        "difference_update",
        "discard",
        "extend",
        "extendleft",
        "insert",
        "intersection_update",
        "pop",
        "popitem",
        "popleft",
        "put",
        "put_nowait",
        "remove",
        "setdefault",
        "sort",
        "reverse",
        "symmetric_difference_update",
        "update",
        "__setitem__",
        "__delitem__",
    }
)


@dataclass(frozen=True)
class SharedContainer:
    """``key`` is ``module:name``, ``module:Class.name`` or ``module:function(argument)``.

    ``kind`` says what was seen: ``container``, ``cached function``, ``default argument`` or
    ``held by instance``.
    """

    key: str
    line: int
    kind: str


@dataclass(frozen=True)
class Inventory:
    """What was found, and what of it is not accounted for."""

    found: tuple[SharedContainer, ...]
    unlisted: tuple[SharedContainer, ...]
    constants: tuple[SharedContainer, ...]
    stale: tuple[str, ...]
    without_reason: tuple[str, ...]

    @property
    def problems(self) -> list[str]:
        return [
            *(f"{c.key} (line {c.line}): shared {c.kind}, no reason listed" for c in self.unlisted),
            *(f"{key}: listed, but no such container needs it" for key in self.stale),
            *(f"{key}: listed without a reason" for key in self.without_reason),
        ]


def read_sources(root: Path) -> dict[str, str]:
    """Module name and text of every ``.py`` file below ``root``, ``root`` being the package."""
    sources = {}
    for path in sorted(root.rglob("*.py")):
        parts = list(path.relative_to(root.parent).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        sources[".".join(parts)] = path.read_text(encoding="utf-8")
    return sources


def _name(node: ast.AST) -> str:
    """The last part of ``a.b.C``, ``C()`` or ``C[int]``."""
    while isinstance(node, ast.Call | ast.Subscript):
        node = node.func if isinstance(node, ast.Call) else node.value
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _statements(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    """The statements of a module or class body, also inside ``if``, ``try``, ``with``, loops."""
    for node in body:
        yield node
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            continue
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.stmt):
                yield from _statements([child])
            elif isinstance(child, ast.ExceptHandler | ast.match_case):
                yield from _statements(child.body)


def _assignments(body: list[ast.stmt]) -> Iterator[tuple[str, ast.expr, int, bool]]:
    """Name, value, line and whether it is marked ``Final``."""
    for node in _statements(body):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    yield target.id, node.value, node.lineno, False
        elif (
            isinstance(node, ast.AnnAssign)
            and node.value is not None
            and isinstance(node.target, ast.Name)
        ):
            yield node.target.id, node.value, node.lineno, _name(node.annotation) == "Final"


class _Reader:
    def __init__(self, scoped: Collection[str], containers: Collection[str]) -> None:
        self.scoped, self.containers = frozenset(scoped), _BUILDERS | frozenset(containers)

    def kind(self, value: ast.expr) -> str | None:
        if isinstance(value, _DISPLAYS):
            return "container"
        if not isinstance(value, ast.Call):
            return None
        name = _name(value)
        if name in self.scoped:
            return None
        if name == "field":  # a dataclass field gives every instance its own
            return None
        if name in _MEMOS or (isinstance(value.func, ast.Call) and _name(value.func) in _MEMOS):
            return "cached function"
        if name in self.containers:
            return "container"
        # ContextVar binds its value to a context, but a mutable default is one for all.
        if name == "ContextVar" and any(
            k.arg == "default" and self.kind(k.value) for k in value.keywords
        ):
            return "container"
        return None

    def per_instance(self, node: ast.ClassDef) -> Iterator[tuple[str, int]]:
        """Containers that each instance of the class holds."""
        for name, value, line, _ in _assignments(node.body):
            if isinstance(value, ast.Call) and _name(value) == "field":
                factory = next(
                    (k.value for k in value.keywords if k.arg == "default_factory"), None
                )
                if factory is not None and _name(factory) in self.containers:
                    yield name, line
        for method in node.body:
            if isinstance(method, ast.FunctionDef) and method.name in {"__init__", "__post_init__"}:
                for inner in ast.walk(method):
                    if isinstance(inner, ast.Assign | ast.AnnAssign) and inner.value is not None:
                        targets = inner.targets if isinstance(inner, ast.Assign) else [inner.target]
                        for target in targets:
                            if (
                                isinstance(target, ast.Attribute)
                                and _name(target.value) == "self"
                                and self.kind(inner.value)
                            ):
                                yield target.attr, inner.lineno


def _written_names(trees: Mapping[str, ast.Module]) -> set[str]:
    """Every name that something is stored into, deleted from or mutated through."""
    written: set[str] = set()
    for tree in trees.values():
        for node in ast.walk(tree):
            if isinstance(node, ast.Subscript | ast.Attribute) and isinstance(
                node.ctx, ast.Store | ast.Del
            ):
                written.add(_name(node.value))
                if isinstance(node, ast.Attribute):
                    written.add(node.attr)
            elif isinstance(node, ast.AugAssign):
                written.add(_name(node.target))
            elif isinstance(node, ast.Global):
                written.update(node.names)
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in _MUTATORS
            ):
                written.add(_name(node.func.value))
    return written


def find_shared_containers(
    sources: Mapping[str, str],
    listed: Mapping[str, str] | None = None,
    *,
    scoped: Collection[str] = (),
    containers: Collection[str] = (),
) -> Inventory:
    """Look through ``sources`` (module name to text) for containers that everybody shares.

    Found are module and class level lists, dicts, sets, queues and the like, functions under
    ``cache`` or ``lru_cache``, mutable default arguments, and containers that an object holds
    which is created once at module level from a class in ``sources``.

    ``listed`` maps a key to the reason why sharing is right. ``scoped`` names your own types that
    keep values apart by scope (a call to one is not reported); ``containers`` names further types
    that do not. A constant passes by rule: an upper case name or ``Final``, not empty, and no
    write through that name anywhere in ``sources``.

    Seen is only what the source says: not containers built by other factories, added later with
    ``setattr``, changed through another name, or held by objects that are created inside
    functions. Raises ``SyntaxError`` for a file that does not parse.
    """
    listed = dict(listed or {})
    trees = {module: ast.parse(text, module) for module, text in sources.items()}
    reader = _Reader(scoped, containers)
    classes = {
        node.name: node
        for tree in trees.values()
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
    }
    written = _written_names(trees)
    found: list[SharedContainer] = []
    constants: list[SharedContainer] = []

    def add(key: str, line: int, kind: str) -> None:
        found.append(SharedContainer(key, line, kind))

    def scope(module: str, body: list[ast.stmt], prefix: str) -> None:
        for name, value, line, final in _assignments(body):
            if name.startswith("__") and name.endswith("__"):
                continue
            key = f"{module}:{prefix}{name}"
            kind = reader.kind(value)
            if kind:
                empty = isinstance(value, ast.Call) and not value.args and not value.keywords
                empty = empty or (isinstance(value, ast.List | ast.Set) and not value.elts)
                empty = empty or (isinstance(value, ast.Dict) and not value.keys)
                constant = (name.isupper() or final) and not empty and name not in written
                if constant and kind == "container":
                    constants.append(SharedContainer(key, line, kind))
                else:
                    add(key, line, kind)
            elif not prefix and isinstance(value, ast.Call) and _name(value) in classes:
                for attribute, at in reader.per_instance(classes[_name(value)]):
                    add(f"{key}.{attribute}", at, "held by instance")
        for node in _statements(body):
            if isinstance(node, ast.ClassDef):
                scope(module, node.body, f"{prefix}{node.name}.")
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                if any(_name(d) in _MEMOS for d in node.decorator_list):
                    add(f"{module}:{prefix}{node.name}", node.lineno, "cached function")
                arguments = node.args
                positional = [*arguments.posonlyargs, *arguments.args]
                pairs = [
                    *zip(positional[::-1], arguments.defaults[::-1], strict=False),
                    *zip(arguments.kwonlyargs, arguments.kw_defaults, strict=True),
                ]
                for argument, default in pairs:
                    if default is not None and reader.kind(default):
                        key = f"{module}:{prefix}{node.name}({argument.arg})"
                        add(key, default.lineno, "default argument")

    for module, tree in trees.items():
        scope(module, tree.body, "")
    found.sort(key=lambda c: c.key)
    keys = {c.key for c in found}
    return Inventory(
        found=tuple(found),
        unlisted=tuple(c for c in found if c.key not in listed),
        constants=tuple(sorted(constants, key=lambda c: c.key)),
        stale=tuple(sorted(set(listed) - keys)),
        without_reason=tuple(sorted(k for k in set(listed) & keys if not listed[k].strip())),
    )
