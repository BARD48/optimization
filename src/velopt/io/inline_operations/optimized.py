"""Compute marked expressions inside streamed text, before the reader sees them.

The producer writes ``{{=17*23}}`` where the result belongs. The relay holds back whatever may be
a marker, wherever the chunks end, evaluates the expression with a restricted evaluator and passes
on the value in its place. A producer that can go on from a given beginning is stopped after a
value and restarted, so that the rest of its text rests on the real number.
"""

from __future__ import annotations

import ast
import re
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator, Callable
from dataclasses import dataclass, field
from fractions import Fraction

_ALLOWED = re.compile(r"[0-9.+\-*/() \t\r\n]*")


class NotComputable(ValueError):
    """The default evaluator refuses the expression."""


def arithmetic(
    expression: str,
    *,
    max_length: int = 200,
    max_depth: int = 40,
    max_bits: int = 512,
) -> str:
    """The exact value of a small sum, as text. The expression is parsed, never executed.

    Allowed are decimal numbers, ``+ - * /``, brackets and unary plus and minus. There are no
    powers, names, calls or exponent notation. A value with a finite decimal form is written so
    (``0.1+0.2`` is ``0.3``), any other as a fraction (``1/3``). :class:`NotComputable` for
    anything else, for a division by zero and for what is over one of the limits: characters,
    nesting of the syntax tree, bits of a numerator or denominator.
    """
    if len(expression) > max_length or not _ALLOWED.fullmatch(expression):
        raise NotComputable("too long, or a character that is not allowed")
    source = expression.strip()
    try:
        tree = ast.parse(source, mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise NotComputable("not an expression") from error

    def bounded(value: Fraction) -> Fraction:
        if max(value.numerator.bit_length(), value.denominator.bit_length()) > max_bits:
            raise NotComputable("a number is too large")
        return value

    def value_of(node: ast.expr, depth: int) -> Fraction:
        if depth > max_depth:
            raise NotComputable("nested too deeply")
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            # From the written digits, not from the binary float.
            written = ast.get_source_segment(source, node)
            if written is None:
                raise NotComputable("a number cannot be read")
            return bounded(Fraction(written))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd | ast.USub):
            inner = value_of(node.operand, depth + 1)
            return -inner if isinstance(node.op, ast.USub) else inner
        if isinstance(node, ast.BinOp):
            left, right = value_of(node.left, depth + 1), value_of(node.right, depth + 1)
            if isinstance(node.op, ast.Add):
                return bounded(left + right)
            if isinstance(node.op, ast.Sub):
                return bounded(left - right)
            if isinstance(node.op, ast.Mult):
                return bounded(left * right)
            if isinstance(node.op, ast.Div):
                if not right:
                    raise NotComputable("division by zero")
                return bounded(left / right)
        raise NotComputable("only numbers, + - * / and brackets")

    return _written(value_of(tree.body, 0))


def _written(value: Fraction) -> str:
    rest, twos, fives = value.denominator, 0, 0
    while rest % 2 == 0:
        rest, twos = rest // 2, twos + 1
    while rest % 5 == 0:
        rest, fives = rest // 5, fives + 1
    if rest != 1:
        return f"{value.numerator}/{value.denominator}"
    places = max(twos, fives)
    digits = str(abs(value.numerator) * 10**places // value.denominator).rjust(places + 1, "0")
    if places:
        digits = f"{digits[:-places]}.{digits[-places:]}"
    return f"-{digits}" if value < 0 else digits


@dataclass(frozen=True)
class Computed:
    """One marker: what was written and what the reader got. ``ok`` is false for the plain text."""

    expression: str
    value: str
    ok: bool


@dataclass
class InlineUsage:
    """``runs`` counts the producer: the first one and each continuation."""

    runs: int = 0
    computed: int = 0
    failed: int = 0
    unclosed: int = 0
    results: list[Computed] = field(default_factory=list)


Produce = Callable[[], AsyncIterable[str]]
#: ``resume(text_so_far, results)`` writes only what comes after ``text_so_far``.
Resume = Callable[[str, tuple[Computed, ...]], AsyncIterable[str]]


class _Joiner:
    """Keeps a value apart from digits next to it: ``12`` then ``5`` must not read ``125``."""

    def __init__(self) -> None:
        self._tail = ""  # the last two characters passed on
        self._after_value = False
        self._separator = ""  # a "." or "," after a value, waiting for the next character

    def value(self, value: str) -> str:
        before = self._separator
        self._separator = ""
        seen = (self._tail + before)[-2:]
        joins = seen[-1:].isdigit() or (seen[-1:] in (".", ",") and seen[:-1].isdigit())
        gap = " " if joins and value[:1].isdigit() else ""
        out = gap + before if before else gap
        out += value
        self._after_value = value[-1:].isdigit()
        return self._note(out)

    def text(self, text: str) -> str:
        if not text:
            return ""
        if self._after_value:
            text = self._separator + text
            self._separator = ""
            if text in (".", ","):
                self._separator = text
                return ""
            self._after_value = False
            if text[0].isdigit() or (text[0] in ".," and text[1].isdigit()):
                text = " " + text
        return self._note(text)

    def end(self) -> str:
        rest, self._separator = self._separator, ""
        return self._note(rest)

    def _note(self, out: str) -> str:
        self._tail = (self._tail + out)[-2:]
        return out


class InlineOperations:
    """For one text: :meth:`stream` passes it on with every marker replaced by its value.

    A marker is ``opening``, at most ``limit`` characters, ``closing``. The first ``closing`` after
    an ``opening`` ends it. An opening that is not closed within ``limit``, or before the end of
    the text, is not a marker and is passed on as it is; so is the beginning of an opening at the
    end. ``evaluate`` gets what is between the two. If it raises, returns no text, or returns text
    with the opening in it, the reader gets ``unable`` instead. A space is put between a value and
    a digit next to it (also over a ``.`` or ``,``).

    With ``resume``, the producer is stopped after each computed value and started again from the
    text so far, at most ``continuations`` times; after that values are put in and the last
    producer runs on. The old producer is closed before the new one starts. For one consumer.
    """

    def __init__(
        self,
        *,
        evaluate: Callable[[str], str] = arithmetic,
        opening: str = "{{=",
        closing: str = "}}",
        limit: int = 200,
        continuations: int = 8,
        unable: str = "[not computable]",
    ) -> None:
        if not opening or not closing or limit < 0 or continuations < 0:
            raise ValueError("markers must not be empty, limit and continuations not negative")
        if opening in unable:
            raise ValueError("the plain text must not hold the opening marker")
        self._evaluate, self._opening, self._closing = evaluate, opening, closing
        self._limit, self._continuations, self._unable = limit, continuations, unable
        self._started = False
        self.usage = InlineUsage()

    async def stream(
        self, produce: Produce, resume: Resume | None = None
    ) -> AsyncGenerator[str, None]:
        """Yield the text of ``produce`` with its values. Use ``contextlib.aclosing``.

        Errors of the producers are passed on; text still held back is then not delivered.
        """
        if self._started:
            raise RuntimeError("one InlineOperations is for one text")
        self._started = True
        join = _Joiner()
        sent: list[str] = []  # kept only for resume
        held = ""
        items: AsyncIterator[str] | None = None
        try:
            self.usage.runs = 1
            items = aiter(produce())
            while True:
                chunk = await anext(items, None)
                final = chunk is None
                held += chunk or ""
                again = False
                while not again:
                    plain, computed, held = self._next(held, final)
                    out = join.text(plain)
                    if computed is not None:
                        out += join.value(computed.value)
                        again = (
                            resume is not None
                            and computed.ok
                            and self.usage.runs <= self._continuations
                        )
                    if out:
                        if resume is not None:
                            sent.append(out)
                        yield out
                    if computed is None:
                        break
                if again and resume is not None:
                    held = ""  # written without knowing the value
                    old, items = items, None
                    await _close(old)
                    self.usage.runs += 1
                    items = aiter(resume("".join(sent), tuple(self.usage.results)))
                elif final:
                    break
            if rest := join.end():
                yield rest
        finally:
            if items is not None:
                await _close(items)

    def _next(self, held: str, final: bool) -> tuple[str, Computed | None, str]:
        """Text that is safe now, the marker that follows it if complete, and what stays."""
        opening, closing = self._opening, self._closing
        look = 0
        while True:
            start = held.find(opening, look)
            if start < 0:
                keep = 0
                if not final:
                    for size in range(min(len(opening) - 1, len(held) - look), 0, -1):
                        if held.endswith(opening[:size]):
                            keep = size
                            break
                return held[: len(held) - keep], None, held[len(held) - keep :]
            inner = start + len(opening)
            window = inner + self._limit + len(closing)
            end = held.find(closing, inner, window)
            if end >= 0:
                computed = self._compute(held[inner:end])
                return held[:start], computed, held[end + len(closing) :]
            if len(held) < window and not final:
                return held[:start], None, held[start:]
            self.usage.unclosed += 1
            look = start + 1

    def _compute(self, expression: str) -> Computed:
        try:
            value = self._evaluate(expression)
            ok = isinstance(value, str) and self._opening not in value
        except Exception:
            ok = False
        if ok:
            self.usage.computed += 1
        else:
            value = self._unable
            self.usage.failed += 1
        computed = Computed(expression, value, ok)
        self.usage.results.append(computed)
        return computed


async def _close(items: AsyncIterator[str]) -> None:
    close = getattr(items, "aclose", None)
    if close is not None:
        await close()
