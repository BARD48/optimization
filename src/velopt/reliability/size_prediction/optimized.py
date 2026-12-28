"""Refuse a number or a text that would be too large before computing it.

``9**9**9`` is seven characters long. Its result has hundreds of millions of digits, and while the
interpreter works on it neither a signal, a timeout nor another thread gets a turn. The size of a
power, a shift, a product or a repetition follows from its operands, so it can be checked first.
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable
from typing import Any

#: Below 4300 decimal digits, where Python refuses to print an integer.
MAX_BITS = 10_000
MAX_TEXT = 10_000


class ExpressionError(ValueError):
    """The text is not an expression of the kind that is evaluated here."""


class TooLarge(ExpressionError):
    """The expression, its result or a step on the way would be above a limit."""


def bounded_power(base: int, exponent: int, *, max_bits: int = MAX_BITS) -> int | float:
    """``base**exponent``, or :class:`TooLarge` if the result has more than ``max_bits`` bits.

    A result far above the limit is never computed: the work is bounded by twice the limit.
    A negative exponent gives a float, as in Python.
    """
    if exponent > 0 and not -1 <= base <= 1:
        # With b bits in the base, the result has at least (b - 1) * exponent + 1 bits and at most
        # b * exponent, less than twice as many. The first number is enough to refuse for certain.
        if (base.bit_length() - 1) * exponent >= max_bits:
            raise TooLarge(f"a power with more than {max_bits} bits")
        return _checked(base**exponent, max_bits)
    return base**exponent


def bounded_eval(
    expression: str,
    *,
    max_bits: int = MAX_BITS,
    max_text: int = MAX_TEXT,
    max_length: int = 1000,
) -> int | float | str:
    """The value of an arithmetic expression, the same as Python's, with every step bounded.

    Understood are integers, floats and text literals with ``+ - * / // % ** << >> & | ^ ~``; text
    can be joined and repeated. No integer on the way may have more than ``max_bits`` bits and no
    text more than ``max_text`` characters. Names, calls, attributes, indexes, formatting,
    comparisons and complex numbers are refused.

    Raises :class:`ExpressionError` or its subclass :class:`TooLarge`. Errors of the arithmetic
    itself are Python's own, such as ``ZeroDivisionError``, ``OverflowError`` or ``TypeError``.
    """
    if len(expression) > max_length:
        raise TooLarge(f"an expression longer than {max_length} characters")
    try:
        tree = ast.parse(expression.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        # The last two are the parser's answer to deep nesting in a text of bounded length.
        raise ExpressionError("not a valid expression") from None
    values: list[Any] = []
    for node in _operands_first(tree):
        if isinstance(node, ast.Constant):
            values.append(_constant(node.value, max_bits, max_text))
        elif isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            values.append(_checked(_UNARY[type(node.op)](values.pop()), max_bits))
        elif isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            right, left = values.pop(), values.pop()
            values.append(_apply(type(node.op), left, right, max_bits, max_text))
        else:
            raise ExpressionError(f"{type(node).__name__} is not allowed")
    result: int | float | str = values.pop()
    return result


def _operands_first(tree: ast.expr) -> list[ast.expr]:
    """All nodes, operands before their operator and left before right. No recursion."""
    order, waiting = [], [tree]
    while waiting:
        node = waiting.pop()
        order.append(node)
        if isinstance(node, ast.BinOp):
            waiting += (node.left, node.right)
        elif isinstance(node, ast.UnaryOp):
            waiting.append(node.operand)
    order.reverse()
    return order


def _constant(value: object, max_bits: int, max_text: int) -> int | float | str:
    if type(value) is str and len(value) > max_text:
        raise TooLarge(f"a text longer than {max_text} characters")
    if type(value) not in (int, float, str):  # exact types: True is not a number here
        raise ExpressionError(f"a constant of type {type(value).__name__} is not allowed")
    return _checked(value, max_bits)


def _checked(value: Any, max_bits: int) -> Any:
    if isinstance(value, int) and value.bit_length() > max_bits:
        raise TooLarge(f"a number with more than {max_bits} bits")
    return value


def _apply(kind: type[ast.operator], left: Any, right: Any, max_bits: int, max_text: int) -> Any:
    if isinstance(left, str) or isinstance(right, str):
        return _apply_text(kind, left, right, max_text)
    if isinstance(left, int) and isinstance(right, int):
        if kind is ast.Pow:
            return bounded_power(left, right, max_bits=max_bits)
        if kind is ast.LShift and left and left.bit_length() + right > max_bits:
            raise TooLarge(f"a shift to more than {max_bits} bits")
        # No check before a product: its size is at most that of both operands together.
    result = _BINARY[kind](left, right)
    if isinstance(result, complex):  # a negative number to a fractional power
        raise ExpressionError("the result is a complex number")
    return _checked(result, max_bits)


def _apply_text(kind: type[ast.operator], left: Any, right: Any, max_text: int) -> str:
    if kind is ast.Add and isinstance(left, str) and isinstance(right, str):
        size = len(left) + len(right)
    elif kind is ast.Mult and (isinstance(left, int) or isinstance(right, int)):
        size = len(left) * right if isinstance(left, str) else left * len(right)
    else:
        raise ExpressionError("text can only be joined and repeated")
    if size > max_text:
        raise TooLarge(f"a text longer than {max_text} characters")
    joined: str = _BINARY[kind](left, right)
    return joined


_BINARY: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
}
_UNARY: dict[type[ast.unaryop], Callable[[Any], Any]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
    ast.Invert: operator.invert,
}
