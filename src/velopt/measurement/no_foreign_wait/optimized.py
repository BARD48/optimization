"""Find code that waits for something else while it holds a database transaction open.

A transaction keeps a connection. If the code in it waits for a web service, a lock or a second
connection, the connection is taken for that long, and a small pool runs dry; with a second
connection from the same pool it can even stand still for ever. Reviews overlook such a line, and
tests never notice it. The syntax tree shows it: inside of a transaction block, only the objects of
that transaction may be waited for.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

#: Names of the functions and methods whose result is used in ``with`` to open a transaction.
TRANSACTIONS = frozenset({"transaction", "begin", "begin_nested", "atomic"})
#: Ordinary calls that wait, by their full name or that of their module.
BLOCKING = frozenset(
    {
        *("time.sleep", "requests", "httpx", "urllib.request.urlopen", "subprocess", "smtplib"),
        "socket.create_connection",
    }
)
#: Methods that wait for a lock or for another connection, whatever they are called on.
ACQUIRING = frozenset({"acquire", "getconn", "connection", "connect"})
#: These only wait for what they are given.
_WRAPPERS = frozenset({"asyncio.wait_for", "asyncio.shield"})


@dataclass(frozen=True, order=True)
class ForeignWait:
    """One place that waits for ``what`` inside of the transaction opened in another line."""

    file: str
    line: int
    what: str
    transaction_line: int

    def __str__(self) -> str:
        return (
            f"{self.file}:{self.line}: waits for {self.what} inside of the transaction "
            f"opened in line {self.transaction_line}"
        )


def _starts_with(name: str, prefixes: Iterable[str]) -> bool:
    return any(name == prefix or name.startswith(f"{prefix}.") for prefix in prefixes)


class _Finder(ast.NodeVisitor):
    def __init__(
        self,
        file: str,
        transactions: Collection[str],
        allowed: Collection[str],
        blocking: Collection[str],
    ) -> None:
        self.found: list[ForeignWait] = []
        self._file, self._transactions = file, transactions
        self._allowed, self._blocking = allowed, blocking
        self._alias: dict[str, str] = {}  # what a name stands for
        self._imported: set[str] = set()  # full names from "from x import y"
        self._modules: set[str] = set()  # and from "import x"
        self._line: int | None = None  # of the transaction around the present place
        self._owners: frozenset[str] = frozenset()  # what belongs to that transaction
        self._awaited: set[int] = set()

    # What an expression is called: "conn.cursor().execute" for conn.cursor().execute(...)

    def _name(self, node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return self._alias.get(node.id, node.id)
        if isinstance(node, ast.Attribute):
            owner = self._name(node.value)
            return f"{owner}.{node.attr}" if owner else ""
        if isinstance(node, ast.Call):
            name = self._name(node.func)
            return f"{name}()" if name else ""
        if isinstance(node, ast.Await | ast.Subscript | ast.Starred):
            return self._name(node.value)
        return ""

    def _fits(self, node: ast.AST) -> bool:
        """Whether waiting for this is waiting for the transaction's own connection."""
        if isinstance(node, ast.Call) and self._name(node.func) in _WRAPPERS and node.args:
            return self._fits(node.args[0])
        name = self._name(node)
        if _starts_with(name.removesuffix("()"), self._allowed):
            return True
        last = name.removesuffix("()").rpartition(".")[2]
        return _starts_with(name, self._owners) and last not in ACQUIRING

    def _report(self, node: ast.expr) -> None:
        shown = ast.unparse(node.func if isinstance(node, ast.Call) else node)
        shown = shown if len(shown) <= 60 else f"{shown[:57]}..."
        assert self._line is not None
        self.found.append(ForeignWait(self._file, node.lineno, shown, self._line))

    # Waiting

    def visit_Await(self, node: ast.Await) -> None:
        self._awaited.add(id(node.value))
        if self._line is not None and not self._fits(node.value):
            self._report(node.value)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if self._line is not None and id(node) not in self._awaited:
            name = self._name(node.func)
            waits = name.rpartition(".")[2] in ACQUIRING or (
                _starts_with(name, self._blocking) and "()" not in name  # its result is there
            )
            if waits and "." in name and not _starts_with(name, self._allowed):
                self._report(node)
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self._iterated(node.iter)
        self.generic_visit(node)

    def visit_comprehension(self, node: ast.comprehension) -> None:
        if node.is_async:
            self._iterated(node.iter)
        self.generic_visit(node)

    def _iterated(self, node: ast.expr) -> None:
        self._awaited.add(id(node))
        if self._line is not None and not self._fits(node):
            self._report(node)

    # Transactions

    def visit_With(self, node: ast.With) -> None:
        self._block(node, waits=False)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        self._block(node, waits=True)

    def _block(self, node: ast.With | ast.AsyncWith, *, waits: bool) -> None:
        before = self._line, self._owners
        for item in node.items:  # each one is entered inside of those before it
            expression = item.context_expr
            if waits:
                self._awaited.add(id(expression))
                if self._line is not None and not self._fits(expression):
                    self._report(expression)
            self.visit(expression)
            opened = self._opened(expression)
            targets = [
                name.id
                for name in ast.walk(item.optional_vars or ast.Pass())
                if isinstance(name, ast.Name)
            ]
            for name in targets:
                self._alias.pop(name, None)
            if opened is not None:
                self._line = expression.lineno if self._line is None else self._line
                self._owners |= opened | set(targets)
            elif waits and self._line is not None and self._fits(expression):
                self._owners |= set(targets)  # such as a cursor
        for statement in node.body:
            self.visit(statement)
        self._line, self._owners = before

    def _opened(self, expression: ast.expr) -> frozenset[str] | None:
        """If this opens a transaction, the names that belong to it."""
        name = self._name(expression)
        receiver, _, last = name.removesuffix("()").rpartition(".")
        if not name.endswith("()") or last not in self._transactions:
            return None
        call = expression.value if isinstance(expression, ast.Await) else expression
        if isinstance(call, ast.Call) and (not receiver or self._is_function(call.func)):
            return frozenset(filter(None, map(self._name, call.args)))  # transaction(conn)
        return frozenset({receiver})

    def _is_function(self, node: ast.expr) -> bool:
        """Whether it was imported itself, or is taken from an imported module."""
        if isinstance(node, ast.Name):
            return self._name(node) in self._imported
        root = node.value if isinstance(node, ast.Attribute) else node
        return isinstance(root, ast.Name) and self._alias.get(root.id) in self._modules

    # Names

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            full = alias.name if alias.asname else alias.name.partition(".")[0]
            self._alias[alias.asname or full] = full
            self._modules.add(full)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            full = f"{'.' * node.level}{node.module or ''}.{alias.name}".strip(".")
            self._alias[alias.asname or alias.name] = full
            self._imported.add(full)

    def visit_Assign(self, node: ast.Assign) -> None:
        self.visit(node.value)
        name = self._name(node.value)
        for target in node.targets:
            if isinstance(target, ast.Name):
                if name and name != target.id:
                    self._alias[target.id] = name
                else:
                    self._alias.pop(target.id, None)
            else:
                self.visit(target)

    # A function that is defined in a block does not run there.

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for part in (*node.decorator_list, *node.args.defaults, *node.args.kw_defaults):
            if part is not None:
                self.visit(part)
        arguments = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
        self._elsewhere(node.body, [argument.arg for argument in arguments])

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node: ast.Lambda) -> None:
        self._elsewhere([node.body], [argument.arg for argument in node.args.args])

    def _elsewhere(self, body: Sequence[ast.AST], arguments: Iterable[str]) -> None:
        before = self._line, self._owners, self._alias
        self._line, self._owners, self._alias = None, frozenset(), dict(self._alias)
        for name in arguments:
            self._alias.pop(name, None)
        for part in body:
            self.visit(part)
        self._line, self._owners, self._alias = before


def find_waits_in_transactions(
    source: str,
    file: str = "<string>",
    *,
    allowed: Collection[str] = (),
    transactions: Collection[str] = TRANSACTIONS,
    blocking: Collection[str] = BLOCKING,
) -> list[ForeignWait]:
    """Every place in ``source`` that waits for something foreign inside of a transaction.

    A transaction is a ``with`` or ``async with`` block on a call of one of ``transactions``. In it,
    ``await``, ``async for`` and ``async with`` may only use the object the transaction was opened
    on, the name after ``as``, and what comes from them, such as cursors. Ordinary calls are
    reported if their name begins with one of ``blocking``, or if they get a lock or a connection.

    ``allowed`` names exceptions, as written in the code after imports are resolved: ``"audit"``
    also allows ``audit.write``. The code is only read, never run. Raises ``SyntaxError``.
    """
    finder = _Finder(file, transactions, allowed, blocking)
    finder.visit(ast.parse(source, file))
    return sorted(finder.found)


def main(arguments: Sequence[str] | None = None) -> int:
    """``python optimized.py [--allow NAME] FILE_OR_FOLDER ...``: 1 if anything was found."""
    given = list(sys.argv[1:] if arguments is None else arguments)
    allowed, paths = [], []
    while given:
        word = given.pop(0)
        if word == "--allow" and given:
            allowed.append(given.pop(0))
        else:
            paths.append(Path(word))
    if not paths:
        print(main.__doc__, file=sys.stderr)
        return 2
    count = 0
    for path in paths:
        for file in sorted(path.rglob("*.py")) if path.is_dir() else [path]:
            text = file.read_text(encoding="utf-8-sig")
            for wait in find_waits_in_transactions(text, str(file), allowed=allowed):
                print(wait)
                count += 1
    return 1 if count else 0


if __name__ == "__main__":
    raise SystemExit(main())
